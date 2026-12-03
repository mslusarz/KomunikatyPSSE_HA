#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright 2026 Marcin Ślusarz <marcin.slusarz@gmail.com>

"""Pobierz komunikaty PSSE z Gov.pl dla miejscowości z ostatnich N dni."""

import argparse
import json
import logging
import re
import sys
import unicodedata
from dataclasses import dataclass
from datetime import date
from io import BytesIO
from urllib.parse import parse_qs, urlencode, urljoin, urlsplit, urlunsplit
from urllib.request import Request, urlopen

from bs4 import BeautifulSoup
from pypdf import PdfReader
from pypdf.errors import PyPdfError


DEFAULT_SOURCE = "https://www.gov.pl/web/psse-pruszcz-gdanski/komunikaty"
logger = logging.getLogger(__name__)
DATE = re.compile(
    r"\b(?:(\d{1,2})[./-](\d{1,2})[./-](\d{4})\b|(\d{4})-(\d{2})-(\d{2})(?=\b|T\d))"
)
PDF_HEADING = re.compile(r"^\s*(?:komunikat|informacja|ogłoszenie)\s+(?:nr\.?\s+|\d+\s*/)", re.I | re.M)
PDF_RECIPIENTS = re.compile(r"\b(?:otrzymuje|otrzymują|rozdzielnik)\s*:", re.I)
PUBLICATION_DATE = ".date, time, .article-date"
SERVICE_AREA = re.compile(r"\bzaopatruj\w+ (?:w wode )?miejscowosci (.+)")
PARTIAL_AREA = re.compile(r"\b(?:m in|miedzy innymi|i inne|oraz inne|itp|itd)\b")


@dataclass(frozen=True)
class Entry:
    url: str
    title: str
    day: date | None
    pdf: bool = False


def normalize(value):
    value = unicodedata.normalize("NFKD", value.casefold().replace("ł", "l"))
    value = "".join(char for char in value if not unicodedata.combining(char))
    return " ".join(re.findall(r"[^\W_]+", value))


def first_date(value):
    for day, month, year, iso_year, iso_month, iso_day in DATE.findall(value):
        try:
            return date(int(year or iso_year), int(month or iso_month), int(day or iso_day))
        except ValueError:
            continue
    return None


def read_date_node(node):
    return first_date(node.get("datetime", "")) or first_date(node.get_text(" "))


def publication_date(node):
    for date_node in node.select(PUBLICATION_DATE):
        day = read_date_node(date_node)
        if day:
            return day
    return None


def fetch(url):
    request = Request(url, headers={"User-Agent": "psse-info/1.0"})
    try:
        with urlopen(request, timeout=20) as response:
            return response.geturl(), response.read()
    except OSError as error:
        raise ValueError(f"{url} — {error}") from error


def html(url):
    final_url, data = fetch(url)
    return final_url, BeautifulSoup(data, "html.parser")


def link_text(link):
    label = link.select_one(".title")
    return (label or link).get_text(" ", strip=True)


def preview_date(link, content):
    node = link
    while node is not content:
        dates = node.select(PUBLICATION_DATE)
        if dates:
            if len(dates) == 1:
                return read_date_node(dates[0])
            # Wspólny kontener może zawierać daty wielu komunikatów.
            return None
        if node.name in ("li", "article"):
            return None
        node = node.parent
    return None


def listing_entries(page, base_url):
    source = urlsplit(base_url)
    section = source.path.rstrip("/").rsplit("/", 1)[0] + "/"
    content = page.select_one("main, [role=main], #main-content") or page
    preview_links = {id(link) for link in content.select("a.art-prev[href], .art-prev a[href]")}
    for link in content.select("a[href]"):
        if link.find_parent(["nav", "footer"]):
            continue
        target = urlsplit(urljoin(base_url, link["href"]))
        path = target.path.rstrip("/")
        if target.netloc != source.netloc or not path.startswith(section) or path == source.path.rstrip("/"):
            continue
        title = link_text(link)
        if not title:
            continue
        day = preview_date(link, content)
        if id(link) in preview_links or day:
            yield Entry(urlunsplit(target._replace(fragment="")), title, day)


def listing(url):
    base_url, page = html(url)
    source = urlsplit(base_url)
    query = parse_qs(source.query)
    query.setdefault("size", ["10"])
    page_number = int(query.get("page", ["1"])[0])
    last_page = page_number
    seen = set()
    while True:
        previous_count = len(seen)
        for entry in listing_entries(page, base_url):
            if entry.url in seen:
                continue
            seen.add(entry.url)
            logger.debug("Odczytano z listy — %s — %s — %s", entry.day or "brak daty", entry.title, entry.url)
            yield entry

        if len(seen) == previous_count:
            raise ValueError(f"Nie udało się odczytać listy komunikatów — {base_url}")
        logger.debug("Strona %s — odczytano %s wpisów", page_number, len(seen) - previous_count)

        for link in page.select("a[href]"):
            target = urlsplit(urljoin(base_url, link["href"]))
            number = parse_qs(target.query).get("page", [""])[0]
            if target.netloc == source.netloc and target.path == source.path and number.isdecimal():
                last_page = max(last_page, int(number))
        if page_number >= last_page:
            return
        page_number += 1
        query["page"] = [str(page_number)]
        next_url = urlunsplit(source._replace(query=urlencode(query, doseq=True)))
        base_url, page = html(next_url)
        if int(parse_qs(urlsplit(base_url).query).get("page", ["1"])[0]) != page_number:
            raise ValueError(f"Nie udało się przejść do strony {page_number} — {next_url}")


def attachments(page, url):
    for link in page.select("a[href]"):
        address = urlsplit(urljoin(url, link["href"]))
        if address.netloc != urlsplit(url).netloc:
            continue
        title = link_text(link)
        if address.path.lower().endswith(".pdf") or (
            address.path.startswith("/attachment/") and re.search(r"\.pdf\b", link.get_text(" "), re.I)
        ):
            pdf_url = urlunsplit(address._replace(fragment=""))
            yield Entry(pdf_url, title, first_date(title), pdf=True)


def read_pdf(url):
    _, data = fetch(url)
    try:
        text = "\n".join(page.extract_text() or "" for page in PdfReader(BytesIO(data)).pages).strip()
    except PyPdfError as error:
        print(f"Nie udało się odczytać PDF — {url} — {error}", file=sys.stderr)
        return ""
    if not text:
        print(f"PDF bez warstwy tekstowej — {url}", file=sys.stderr)
    return text


def pdf_subject_text(text):
    heading = PDF_HEADING.search(text)
    if heading:
        text = text[heading.start():]
    return PDF_RECIPIENTS.split(text, maxsplit=1)[0]


def listed_service_area(title):
    match = SERVICE_AREA.search(normalize(title))
    if not match or title.rstrip().endswith(("…", "...")):
        return None
    places = match[1]
    return None if PARTIAL_AREA.search(places) else places


def recent_notices(entries, locality, aliases, start_day, end_day):
    names = [normalize(name) for name in (locality, *aliases)]
    place_pattern = r"\b(?:" + "|".join(re.escape(name) for name in names if name) + r")\b"
    places = re.compile(place_pattern)
    issuer = re.compile(
        r"\b(?:(?:panstwow\w+ powiatow\w+ inspektor\w* sanitarn\w+|"
        r"powiatow\w+ stacj\w+ sanitarno epidemiologiczn\w+|ppis|psse) (?:w|we|z)|"
        r"(?:urzad\w*|urzed\w*|wojt\w*) gminy) " + place_pattern
    )

    def matches(value):
        return places.search(issuer.sub(" ", normalize(value)))

    seen_urls = set()
    standalone_pdfs = set()
    records = []
    seen_titles = set()
    ordered = sorted(entries, key=lambda entry: (entry.day or date.max, not entry.pdf), reverse=True)

    for entry in ordered:
        day = entry.day
        if entry.url in seen_urls:
            logger.debug("Pominięto powtórzony adres — %s", entry.url)
            continue
        if day and not start_day <= day <= end_day:
            logger.debug("Data z listy poza zakresem — %s — %s", day, entry.url)
            continue
        title = entry.title
        service_area = listed_service_area(title)
        if service_area and not matches(service_area):
            logger.debug("Miejscowość poza strefą wskazaną w tytule — %s — %s", service_area, entry.url)
            continue
        if entry.pdf:
            body = read_pdf(entry.url) if not day or not matches(title) else ""
            pdfs = [entry]
        else:
            url, page = html(entry.url)
            main = page.select_one("main, [role=main]") or page
            main = main.select_one("article") or main
            for element in main.select("nav, footer, [role=navigation], [role=contentinfo]"):
                element.decompose()
            heading = main.select_one("h1, h2")
            article_title = heading.get_text(" ", strip=True) if heading else ""
            day = day or publication_date(main) or first_date(title)
            if day and not start_day <= day <= end_day:
                logger.debug("Data artykułu poza zakresem — %s — %s", day, entry.url)
                continue
            body = " ".join(node.get_text(" ", strip=True) for node in main.select(".editor-content"))
            if not body:
                body = " ".join(node.get_text(" ", strip=True) for node in main.select("p, li"))
            body = f"{article_title} {body}"
            pdfs = list(attachments(main, url))
            if not matches(f"{title} {body}"):
                for pdf in pdfs:
                    pdf_text = f"{title} {body} {pdf.title}"
                    if not matches(pdf_text):
                        pdf_text += " " + pdf_subject_text(read_pdf(pdf.url))
                    if matches(pdf_text):
                        body = pdf_text
                        break

        subject = pdf_subject_text(body) if entry.pdf else body
        if not matches(f"{title} {subject}"):
            logger.debug("Brak dopasowania miejscowości — %s", entry.url)
            continue
        day = day or first_date(body)
        if not day:
            print(f"Pominięto komunikat bez daty — {entry.url}", file=sys.stderr)
            continue
        if not start_day <= day <= end_day:
            logger.debug("Data z treści poza zakresem — %s — %s", day, entry.url)
            continue
        pdf_urls = list(dict.fromkeys(pdf.url for pdf in pdfs))
        title_key = (day, normalize(title))
        # Wspólny załącznik pozwala rozpoznać kopię ze strony gminy.
        if title_key in seen_titles:
            logger.debug("Pominięto powtórzony tytuł — %s — %s", day, entry.url)
            continue
        seen_titles.add(title_key)
        seen_urls.add(entry.url)
        if entry.pdf:
            standalone_pdfs.add(entry.url)
        else:
            duplicates = standalone_pdfs.intersection(pdf_urls)
            if duplicates:
                records = [record for record in records if record[1]["url"] not in duplicates]
                standalone_pdfs.difference_update(duplicates)
            seen_urls.update(pdf_urls)
        records.append((day, {
            "data": day.isoformat(),
            "tytul": title,
            "url": entry.url,
            "pdf": pdf_urls,
        }))
        logger.debug("Dodano do wyników — %s — %s", day, entry.url)

    records.sort(key=lambda record: record[0], reverse=True)
    return [record for _, record in records]


def parse_today(value):
    try:
        today = date.fromisoformat(value)
    except ValueError:
        today = None
    if today is None or value != today.isoformat():
        raise argparse.ArgumentTypeError("podaj datę w formacie RRRR-MM-DD")
    return today


def get_notices(locality, aliases, source, materials, days, today):
    start_day = date.fromordinal(max(1, today.toordinal() - days + 1))
    logger.debug("Źródło — %s, zakres — %s do %s", source, start_day, today)
    entries = list(listing(source))
    for materials_url in materials:
        url, page = html(materials_url)
        main_content = page.select_one("main, [role=main], article") or page
        entries.extend(attachments(main_content, url))
    return recent_notices(entries, locality, aliases, start_day, today)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("miejscowosc", help="Nazwa miejscowości, np. Bielkówko")
    parser.add_argument(
        "-n", "--days", type=int, default=5,
        help="Liczba dni łącznie z datą odniesienia (domyślnie 5)",
    )
    parser.add_argument(
        "--today", type=parse_today, default=date.today(),
        help="Data odniesienia RRRR-MM-DD (domyślnie dzisiaj)",
    )
    parser.add_argument("--source", default=DEFAULT_SOURCE, help="Adres listy komunikatów PSSE na Gov.pl")
    parser.add_argument("--materials", action="append", default=[], help="Dodatkowa strona z PDF-ami, np. strona gminy")
    parser.add_argument("--alias", action="append", default=[], help="Dodatkowa forma nazwy, np. Bielkówku")
    parser.add_argument("--debug", action="store_true", help="Wypisz przebieg wyszukiwania na stderr")
    args = parser.parse_args()
    if args.days < 1:
        parser.error("-n musi być większe od zera")
    if not normalize(args.miejscowosc):
        parser.error("Podaj nazwę miejscowości")
    if args.debug:
        logging.basicConfig(level=logging.DEBUG, format="%(message)s")
    try:
        records = get_notices(args.miejscowosc, args.alias, args.source, args.materials, args.days, args.today)
    except ValueError as error:
        print(error, file=sys.stderr)
        return 1
    print(json.dumps(records, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
