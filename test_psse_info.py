# SPDX-License-Identifier: MIT
# Copyright 2026 Marcin Ślusarz <marcin.slusarz@gmail.com>

import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import date
from io import StringIO
from unittest.mock import patch
from urllib.error import URLError

from psse_info import DEFAULT_SOURCE, Entry, listing, main, recent_notices


BASE = "https://www.gov.pl/web/psse-wejherowo"


def fixture_pages(pages):
    def fetch(url):
        return url, ('<meta charset="utf-8">' + pages[url]).encode()

    return patch("psse_info.fetch", side_effect=fetch)


class ListingTests(unittest.TestCase):
    def test_reads_all_notices_from_a_shared_preview_container(self):
        pages = {
            f"{BASE}/komunikaty": """
                <main>
                    <nav><a href="/web/psse-wejherowo/kontakt">Kontakt</a></nav>
                    <ul class="art-prev">
                        <li><span class="date">09.11.2026</span>
                            <a href="gosciecino">Informacja o wodociągu w Gościęcinie</a></li>
                        <li><time datetime="2026-10-28T10:00:00+01:00">28.10.2026</time>
                            <a href="/assets/ikona.png"><img alt="Komunikat"></a>
                            <a href="szpital">Komunikat nr 17/2026 o wodociągu szpitala w Wejherowie</a></li>
                        <li><a href="spotkanie">Spotkanie w Wejherowie</a></li>
                    </ul>
                    <a href="?page=2&amp;size=10">2</a>
                </main>
            """,
            f"{BASE}/komunikaty?size=10&page=2": """
                <main>
                    <a class="art-prev" href="kapino">
                        <span class="date">16.12.2025</span>
                        <span class="title">Komunikat dla Kąpina</span>
                    </a>
                    <ul>
                        <li><time datetime="nieprawidłowa-data">15.12.2025</time>
                            <a href="remont">Ogłoszenie o remoncie w Wejherowie</a></li>
                    </ul>
                </main>
            """,
            f"{BASE}/gosciecino": """
                <main><article><p>Państwowy Powiatowy Inspektor Sanitarny w Wejherowie
                    informuje o wodzie w Gościęcinie.</p></article></main>
            """,
            f"{BASE}/szpital": """
                <main><article><p>Próbki z wodociągu szpitala pobrano 20.10.2026.</p></article></main>
            """,
            f"{BASE}/spotkanie": '<main><article><time datetime="2026-10-27"></time></article></main>',
        }

        with fixture_pages(pages):
            entries = list(listing(f"{BASE}/komunikaty"))
            self.assertEqual(
                [(entry.url, entry.day) for entry in entries],
                [
                    (f"{BASE}/gosciecino", date(2026, 11, 9)),
                    (f"{BASE}/szpital", date(2026, 10, 28)),
                    (f"{BASE}/spotkanie", None),
                    (f"{BASE}/kapino", date(2025, 12, 16)),
                    (f"{BASE}/remont", date(2025, 12, 15)),
                ],
            )
            notices = recent_notices(
                entries, "Wejherowo", ["Wejherowie"], date(2026, 10, 1), date(2026, 12, 4)
            )

        self.assertEqual(
            [(notice["data"], notice["url"]) for notice in notices],
            [
                ("2026-10-28", f"{BASE}/szpital"),
                ("2026-10-27", f"{BASE}/spotkanie"),
            ],
        )


class NoticeMatchingTests(unittest.TestCase):
    def test_publisher_navigation_and_footer_do_not_match_a_locality(self):
        notice = Entry(f"{BASE}/gosciecino", "Informacja o wodociągu Gościęcino", date(2026, 11, 9))
        article = """
            <main><article>
                <nav><ul><li>Powrót do PSSE Wejherowo</li></ul></nav>
                <p>Państwowy Powiatowy Inspektor Sanitarny w Wejherowie informuje o wodzie w Gościęcinie.</p>
                <footer><p>Adres stacji: 84-200 Wejherowo</p></footer>
            </article></main>
        """
        date_range = (date(2026, 11, 1), date(2026, 12, 4))

        with fixture_pages({notice.url: article}):
            self.assertEqual(recent_notices([notice], "Wejherowo", ["Wejherowie"], *date_range), [])
            matches = recent_notices([notice], "Gościęcino", ["Gościęcinie"], *date_range)

        self.assertEqual([item["url"] for item in matches], [notice.url])

    def test_municipal_office_and_pdf_letterhead_do_not_match_a_locality(self):
        notice = Entry(
            f"{BASE}/kapino",
            "Komunikat Inspektora Sanitarnego o przydatności wody w Kąpinie",
            date(2025, 12, 16),
        )
        attachment = "https://www.gov.pl/attachment/kapino"
        article = f"""
            <main><article>
                <p>Urząd Gminy Wejherowo zapewni zastępcze źródło wody dla mieszkańców Kąpina.</p>
                <a href="{attachment}">Komunikat nr 83/2025.pdf</a>
            </article></main>
        """
        document = """
            84-200 Wejherowo, ul. Obrońców Helu 3
            Wejherowo, dnia 16.12.2025 r.
            KOMUNIKAT NR 83/2025
            Komunikat dotyczy Kąpina.
            Urząd Gminy Wejherowo zapewni zastępcze źródło wody.
            Otrzymują: Wójt Gminy Wejherowo, 84-200 Wejherowo
        """
        date_range = (date(2025, 12, 5), date(2026, 12, 4))

        with (
            fixture_pages({notice.url: article}),
            patch("psse_info.read_pdf", return_value=document) as read_pdf,
        ):
            self.assertEqual(recent_notices([notice], "Wejherowo", ["Wejherowie"], *date_range), [])
            read_pdf.assert_called_once_with(attachment)
            matches = recent_notices([notice], "Kąpino", ["Kąpinie"], *date_range)

        self.assertEqual([item["url"] for item in matches], [notice.url])

    def test_pdf_recipients_do_not_determine_notice_locality(self):
        notice = Entry(
            f"{BASE}/slajszewo", "Komunikat nr 12/2026 dla wodociągu Słajszewo", date(2026, 5, 21)
        )
        attachment = "https://www.gov.pl/attachment/maj.pdf"
        article = f"""
            <main><article>
                <p>Państwowy Powiatowy Inspektor Sanitarny w Wejherowie informuje
                o przydatności wody z wodociągu Słajszewo.</p>
                <a href="{attachment}">Komunikat nr 12/2026.pdf</a>
            </article></main>
        """
        date_range = (date(2026, 5, 1), date(2026, 6, 1))

        for heading in ("Otrzymuje:", "Otrzymują:"):
            document = f"""
                Adres wydawcy: 84-200 Wejherowo
                KOMUNIKAT NR 12/2026
                Wodociąg zaopatruje Słajszewo i Biebrowo.
                {heading} 1. Powiatowy Inspektorat Weterynarii w Wejherowie, 84-200 Wejherowo
            """
            with (
                self.subTest(heading=heading),
                fixture_pages({notice.url: article}),
                patch("psse_info.read_pdf", return_value=document),
            ):
                self.assertEqual(recent_notices([notice], "Wejherowo", ["Wejherowie"], *date_range), [])
                matches = recent_notices([notice], "Biebrowo", [], *date_range)
                self.assertEqual([item["url"] for item in matches], [notice.url])

    def test_explicit_service_area_takes_precedence_over_other_mentions(self):
        notice = Entry(
            f"{BASE}/slajszewo",
            "Komunikat nr 12/2026 dla wodociągu Słajszewo zaopatrującego miejscowości Słajszewo i Biebrowo",
            date(2026, 5, 21),
        )
        article = """
            <meta charset="utf-8">
            <main><article>
                <p>Woda w Słajszewie i Biebrowie jest zdatna do spożycia.</p>
                <p>Kontakt z inspektoratem: ul. Obrońców Helu 3, 84-200 Wejherowo.</p>
            </article></main>
        """
        date_range = (date(2026, 5, 1), date(2026, 6, 1))

        with fixture_pages({notice.url: article}) as fetch:
            self.assertEqual(recent_notices([notice], "Wejherowo", ["Wejherowie"], *date_range), [])
            fetch.assert_not_called()
            matches = recent_notices([notice], "Biebrowo", [], *date_range)

        self.assertEqual([item["url"] for item in matches], [notice.url])

    def test_partial_or_truncated_service_area_allows_matching_article_body(self):
        article_url = f"{BASE}/rozszerzenie"
        article = "<main><article><p>Komunikat obejmuje także szkołę w Wejherowie.</p></article></main>"
        date_range = (date(2026, 5, 1), date(2026, 6, 1))

        for area in ("m.in. Biebrowo", "Biebrowo…"):
            notice = Entry(
                article_url,
                f"Komunikat o wodociągu zaopatrującym w wodę miejscowości {area}",
                date(2026, 5, 21),
            )
            with self.subTest(area=area), fixture_pages({article_url: article}):
                matches = recent_notices([notice], "Wejherowo", ["Wejherowie"], *date_range)
                self.assertEqual([item["url"] for item in matches], [article_url])


class CommandLineTests(unittest.TestCase):
    def run_cli(self, pages, *arguments):
        output = StringIO()
        with (
            fixture_pages(pages),
            patch("sys.argv", ["psse_info.py", *arguments]),
            redirect_stdout(output),
        ):
            self.assertEqual(main(), 0)
        return json.loads(output.getvalue())

    def test_source_reads_article_list_and_materials_only_reads_pdfs(self):
        source = f"{BASE}/komunikaty"
        hospital = f"{BASE}/szpital"
        pages = {
            DEFAULT_SOURCE: """
                <main><a class="art-prev" href="bielkowko">
                    <span class="date">28.10.2026</span><span class="title">Komunikat dla Bielkówka</span>
                </a></main>
            """,
            DEFAULT_SOURCE.rsplit("/", 1)[0] + "/bielkowko": "<main><article>Bielkówko</article></main>",
            source: """
                <main><a class="art-prev" href="szpital">
                    <span class="date">28.10.2026</span><span class="title">Szpital w Wejherowie</span>
                </a></main>
            """,
            hospital: "<main><article>Komunikat wodociągu szpitala</article></main>",
        }
        args = ("Wejherowo", "--alias", "Wejherowie", "-n", "365", "--today", "2026-12-04")

        self.assertEqual(self.run_cli(pages, *args, "--materials", source), [])
        self.assertEqual(
            self.run_cli(pages, *args, "--source", source),
            [{"data": "2026-10-28", "tytul": "Szpital w Wejherowie", "url": hospital, "pdf": []}],
        )

    def test_day_window_includes_reference_day_and_filters_before_and_after(self):
        section = DEFAULT_SOURCE.rsplit("/", 1)[0]
        cards = (
            ("przyszly", "23.03.2026", "Ogłoszenie dla Bielkówka"),
            ("szkola", "22.03.2026", "Ogłoszenie dla BIELKOWKO"),
            ("biblioteka", "22.03.2026", "Ogłoszenie biblioteki"),
            ("inna-miejscowosc", "22.03.2026", "Ogłoszenie dla Bielkowa"),
            ("awaria", "21.03.2026", "Informacja dla Bielkówka"),
            ("remont", "20.03.2026", "Prace w Bielkówku"),
            ("stary", "19.03.2026", "Ogłoszenie dla Bielkówka"),
        )
        pages = {
            DEFAULT_SOURCE: "<main>" + "".join(
                f'<a class="art-prev" href="{slug}"><span class="date">{day}</span>'
                f'<span class="title">{title}</span></a>'
                for slug, day, title in cards
            ) + "</main>",
            f"{section}/szkola": "<main><article>Ogłoszenie szkoły</article></main>",
            f"{section}/biblioteka": "<main><article><p>Spotkanie w Bielkówku.</p></article></main>",
            f"{section}/inna-miejscowosc": "<main><article><p>Spotkanie dla wsi Bielkowo.</p></article></main>",
            f"{section}/awaria": "<main><article>Informacja o awarii</article></main>",
            f"{section}/remont": "<main><article><p>Prace rozpoczęto 19.03.2026.</p></article></main>",
        }
        args = ("Bielkówko", "--alias", "Bielkówka", "--alias", "Bielkówku")

        matches = self.run_cli(pages, *args, "-n", "3", "--today", "2026-03-22")
        self.assertEqual(
            [(item["data"], item["url"]) for item in matches],
            [
                ("2026-03-22", f"{section}/szkola"),
                ("2026-03-22", f"{section}/biblioteka"),
                ("2026-03-21", f"{section}/awaria"),
                ("2026-03-20", f"{section}/remont"),
            ],
        )
        self.assertEqual(self.run_cli(pages, *args, "--days", "1", "--today", "2026-03-22"), matches[:2])
        self.assertEqual(self.run_cli(pages, *args, "--days", "1", "--today", "2026-03-25"), [])

        class FixedDate(date):
            @classmethod
            def today(cls):
                return cls(2026, 3, 22)

        with patch("psse_info.date", FixedDate):
            self.assertEqual(self.run_cli(pages, *args, "-n", "1"), matches[:2])

    def test_materials_include_pdf_only_notice_without_duplicating_linked_copy(self):
        section = DEFAULT_SOURCE.rsplit("/", 1)[0]
        materials = f"{section}/gmina-kolbudy"
        linked_pdf = "https://www.gov.pl/attachment/odwolanie"
        standalone_pdf = "https://www.gov.pl/attachment/archiwalny"
        pages = {
            DEFAULT_SOURCE: """
                <main><ul class="art-prev">
                    <li><span class="date">22.03.2026</span><a href="odwolanie">Odwołanie dla Bielkówka</a></li>
                    <li><span class="date">20.03.2026</span><a href="zakaz">Zakaz dla Bielkówka</a></li>
                </ul></main>
            """,
            f"{section}/odwolanie": f'<main><article><a href="{linked_pdf}">Odwołanie.pdf</a></article></main>',
            f"{section}/zakaz": "<main><article>Informacja o zakazie</article></main>",
            materials: f"""
                <main>
                    <a href="{linked_pdf}">Kopia komunikatu dla Bielkówka z 23.03.2026.pdf</a>
                    <a href="{standalone_pdf}">Komunikat z 19.03.2026.pdf</a>
                </main>
            """,
        }

        with patch("psse_info.read_pdf", return_value="Dokument dotyczy miejscowości Bielkówko.") as read_pdf:
            matches = self.run_cli(
                pages, "Bielkówko", "--alias", "Bielkówka", "-n", "7", "--today", "2026-03-23",
                "--materials", materials,
            )

        read_pdf.assert_called_once_with(standalone_pdf)
        self.assertEqual(
            [(item["data"], item["url"], item["pdf"]) for item in matches],
            [
                ("2026-03-22", f"{section}/odwolanie", [linked_pdf]),
                ("2026-03-20", f"{section}/zakaz", []),
                ("2026-03-19", standalone_pdf, [standalone_pdf]),
            ],
        )

    def test_invalid_date_or_day_count_is_rejected_before_fetching(self):
        for options in (("--today", "2026-02-30"), ("--today", "20260521"), ("-n", "0")):
            with (
                self.subTest(options=options),
                patch("sys.argv", ["psse_info.py", "Wejherowo", *options]),
                patch("psse_info.fetch") as fetch,
                redirect_stderr(StringIO()),
                self.assertRaises(SystemExit) as error,
            ):
                main()
            self.assertEqual(error.exception.code, 2)
            fetch.assert_not_called()

    def test_network_failure_is_reported_instead_of_returning_empty_json(self):
        source = f"{BASE}/komunikaty"
        output, errors = StringIO(), StringIO()
        with (
            patch("sys.argv", ["psse_info.py", "Wejherowo", "--source", source]),
            patch("psse_info.urlopen", side_effect=URLError("Temporary failure in name resolution")),
            redirect_stdout(output),
            redirect_stderr(errors),
        ):
            self.assertEqual(main(), 1)

        self.assertEqual(output.getvalue(), "")
        self.assertIn(source, errors.getvalue())
        self.assertIn("Temporary failure in name resolution", errors.getvalue())
