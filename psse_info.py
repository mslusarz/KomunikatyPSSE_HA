#!/usr/bin/env python3
"""Pobierz komunikaty PSSE z Gov.pl dla miejscowości z ostatnich N dni."""

import argparse
import json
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
DATE = re.compile(r"\b(?:(\d{1,2})[./-](\d{1,2})[./-](\d{4})|(\d{4})-(\d{2})-(\d{2}))\b")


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


def publication_date(node):
    date_node = node.select_one(".date, time")
    if date_node is None:
        return None
    return first_date(date_node.get("datetime") or date_node.get_text(" "))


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


def listing(url):
    base_url, page = html(url)
    source = urlsplit(base_url)
    query = parse_qs(source.query)
    query.setdefault("size", ["10"])
    page_number = int(query.get("page", ["1"])[0])
    last_page = page_number
    seen = set()
    while True:
        previews = page.select(".art-prev")
        previous_count = len(seen)
        for preview in previews:
            link = preview if preview.name == "a" else preview.select_one(
                "a.title[href], .title a[href], a[href]:has(.title)"
            )
            if link is None:
                link = preview.select_one("a[href]:not(:has(img))") or preview.select_one("a[href]")
            if link is None or not link.get("href"):
                continue
            article_url = urljoin(base_url, link["href"])
            title = link_text(link)
            if not title or article_url in seen:
                continue
            seen.add(article_url)
            yield Entry(article_url, title, publication_date(preview))

        if len(seen) == previous_count:
            raise ValueError(f"Nie udało się odczytać listy komunikatów — {base_url}")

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


def recent_notices(entries, locality, aliases, start_day, end_day):
    names = [normalize(name) for name in (locality, *aliases)]
    places = re.compile(r"\b(?:" + "|".join(re.escape(name) for name in names if name) + r")\b")

    def matches(value):
        return places.search(normalize(value))

    seen_urls = set()
    standalone_pdfs = set()
    records = []
    seen_titles = set()
    ordered = sorted(entries, key=lambda entry: (entry.day or date.max, not entry.pdf), reverse=True)

    for entry in ordered:
        day = entry.day
        if entry.url in seen_urls or (day and not start_day <= day <= end_day):
            continue
        title = entry.title
        if entry.pdf:
            body = read_pdf(entry.url) if not day or not matches(title) else ""
            pdfs = [entry]
        else:
            url, page = html(entry.url)
            main = page.select_one("main, [role=main], article") or page
            day = day or publication_date(main) or first_date(title)
            if day and not start_day <= day <= end_day:
                continue
            body = " ".join(node.get_text(" ", strip=True) for node in main.select(".editor-content"))
            if not body:
                body = " ".join(node.get_text(" ", strip=True) for node in main.select("p, li"))
            pdfs = list(attachments(main, url))
            if not matches(f"{title} {body}"):
                for pdf in pdfs:
                    pdf_text = f"{title} {body} {pdf.title}"
                    if not matches(pdf_text):
                        pdf_text += " " + read_pdf(pdf.url)
                    if matches(pdf_text):
                        body = pdf_text
                        break

        if not matches(f"{title} {body}"):
            continue
        day = day or first_date(body)
        if not day:
            print(f"Pominięto komunikat bez daty — {entry.url}", file=sys.stderr)
            continue
        if not start_day <= day <= end_day:
            continue
        pdf_urls = list(dict.fromkeys(pdf.url for pdf in pdfs))
        title_key = (day, normalize(title))
        # Wspólny załącznik pozwala rozpoznać kopię ze strony gminy.
        if title_key in seen_titles:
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
    args = parser.parse_args()
    if args.days < 1:
        parser.error("-n musi być większe od zera")
    if not normalize(args.miejscowosc):
        parser.error("Podaj nazwę miejscowości")
    start_day = date.fromordinal(max(1, args.today.toordinal() - args.days + 1))
    try:
        entries = list(listing(args.source))
        for materials in args.materials:
            url, page = html(materials)
            main_content = page.select_one("main, [role=main], article") or page
            entries.extend(attachments(main_content, url))
        records = recent_notices(entries, args.miejscowosc, args.alias, start_day, args.today)
    except ValueError as error:
        print(error, file=sys.stderr)
        return 1
    print(json.dumps(records, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
