"""Czech criminal-record extract: values of personal fields are blacked out by position (synthetic data only)."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import pymupdf as pdf

sys.path.insert(0, str(Path(__file__).resolve().parent))

from anonymizer import documents, extract  # noqa: E402
from anonymizer.leaks import Value, scan_tree
from anonymizer.reasons import advice, reason_code
from anonymizer.rules import Rules
from synthetic_spis import font  # noqa: E402

TESSDATA = os.environ.get("SPISREDAKT_TEST_TESSDATA")
face = font()
TITLE = "Výpis z evidence Rejstříku trestů fyzických osob"
FIELDS = [("Jméno", "Bořivoj"), ("Příjmení", "Zlatohlávek"), ("Rodné příjmení", "Vlkojedová"),
          ("Datum narození", "14. 3. 1985"), ("Místo narození", "Chrudim"),
          ("Státní občanství", "Česká republika"), ("Rodné číslo", "850314/2010"),
          ("Pohlaví", "muž"), ("Číslo žádosti", "ŽR-2026-48213")]
VALUES = [Value("KRESTNI", "Bořivoj"), Value("PRIJMENI", "Zlatohlávek"), Value("PRIJMENI", "Vlkojedová"),
          Value("NAROZENI", "1985-03-14"), Value("RC", "850314/2010")]


def draw(page, layout):
    page.insert_text((60, 70), TITLE, fontsize=16, fontname="cz", fontfile=face)
    for number, (label, value) in enumerate(FIELDS):
        if layout == "inline":
            page.insert_text((60, 120 + 30 * number), f"{label}: {value}", fontsize=12, fontname="cz", fontfile=face)
        elif layout == "below":
            page.insert_text((60, 120 + 48 * number), f"{label}:", fontsize=12, fontname="cz", fontfile=face)
            page.insert_text((60, 136 + 48 * number), value, fontsize=12, fontname="cz", fontfile=face)
        else:
            page.insert_text((60, 120 + 30 * number), label, fontsize=12, fontname="cz", fontfile=face)
            page.insert_text((320, 120 + 30 * number), value, fontsize=12, fontname="cz", fontfile=face)


def make_pdf(path, layout, scan):
    with pdf.open() as document:
        draw(document.new_page(), layout)
        if scan:
            image = document[0].get_pixmap(dpi=200)
            with pdf.open() as flat:
                page = flat.new_page()
                page.insert_image(page.rect, pixmap=image)
                flat.save(path)
        else:
            document.save(path)


@unittest.skipUnless(TESSDATA, "Chybí testovací jazyková data.")
class CzechRegisterTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.root = Path(self.folder.name)

    def tearDown(self):
        self.folder.cleanup()

    def run_layout(self, layout, scan):
        source = self.root / "in.pdf"
        out = self.root / "out"
        out.mkdir(exist_ok=True)
        make_pdf(source, layout, scan)
        documents.redact_pdf(source, out / "out.pdf", Rules(), TESSDATA)
        return out

    def test_every_layout_text_and_scan(self):
        for layout in ("inline", "below", "columns"):
            for scan in (False, True):
                with self.subTest(layout=layout, scan=scan):
                    out = self.run_layout(layout, scan)
                    self.assertEqual(scan_tree(out, VALUES, TESSDATA), {})
                    with pdf.open(out / "out.pdf") as result:
                        self.assertEqual(len(result), 1)

    def test_title_without_fields_is_withheld(self):
        source = self.root / "in.pdf"
        with pdf.open() as document:
            document.new_page().insert_text((60, 70), TITLE, fontsize=16, fontname="cz", fontfile=face)
            document.save(source)
        with self.assertRaises(ValueError) as caught:
            documents.redact_pdf(source, self.root / "out.pdf", Rules(), TESSDATA)
        self.assertEqual(reason_code(caught.exception), "form_fields_missing")
        self.assertNotIn("anonymizer", advice(caught.exception).lower())

    def test_citing_the_title_in_a_letter_is_released(self):
        source = self.root / "in.pdf"
        with pdf.open() as document:
            page = document.new_page()
            page.insert_text((60, 70), "Soud žádá o výpis z evidence Rejstříku trestů povinného.", fontsize=11,
                             fontname="cz", fontfile=face)
            document.save(source)
        documents.redact_pdf(source, self.root / "out.pdf", Rules(), TESSDATA)
        with pdf.open(self.root / "out.pdf") as result:
            self.assertEqual(len(result), 1)

    def test_unredacted_field_holds_the_file(self):
        source = self.root / "in.pdf"
        make_pdf(source, "columns", False)
        with (mock.patch.object(documents, "form_areas", lambda *a, **k: []),
              mock.patch.object(documents, "fill_area", lambda pixmap, rect: None),
              self.assertRaises(ValueError) as caught):
            documents.redact_pdf(source, self.root / "out.pdf", Rules(), TESSDATA)
        self.assertEqual(reason_code(caught.exception), "form_field_unredacted")

    def test_ordinary_czech_pdf_is_unchanged(self):
        source = self.root / "in.pdf"
        out = self.root / "out"
        out.mkdir(exist_ok=True)
        with pdf.open() as document:
            document.new_page().insert_text((60, 70), "Jméno: Pavel Dvořák, telefon 777 123 456", fontsize=12, fontname="cz", fontfile=face)
            document.new_page().insert_text((60, 70), "Žaloba o zaplacení částky 10 000 Kč.", fontsize=12, fontname="cz", fontfile=face)
            document.save(source)
        documents.redact_pdf(source, out / "out.pdf", Rules(), TESSDATA)
        self.assertEqual(scan_tree(out, [Value("TELEFON", "777 123 456")], TESSDATA), {})

    def test_markdown_withholds_register(self):
        source = self.root / "in.pdf"
        make_pdf(source, "inline", False)
        items = list(extract.walk(source, TESSDATA))
        self.assertEqual([getattr(item, "code", None) for item in items], ["withheld_cz_register"])


if __name__ == "__main__":
    unittest.main()
