"""The finished PDF page image is read again by OCR: what the rules still find is blacked out, else held."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import pymupdf as pdf

from anonymizer import documents
from anonymizer.leaks import Value, scan_tree
from anonymizer.reasons import reason_code
from anonymizer.rules import Rules

TESSDATA = os.environ.get("SPISREDAKT_TEST_TESSDATA")
PHONE = "777 123 456"


@unittest.skipUnless(TESSDATA, "Chybí testovací jazyková data.")
class RecheckTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.root = Path(self.folder.name)
        self.source = self.root / "in.pdf"
        with pdf.open() as document:
            document.new_page().insert_text((72, 100), f"Telefon povinného: {PHONE}", fontsize=16)
            document.save(self.source)

    def tearDown(self):
        self.folder.cleanup()

    def test_missed_value_is_healed(self):
        original = documents.redact_geometry
        calls = []

        def first_pass_misses(*arguments, **options):
            calls.append(1)
            return [] if len(calls) == 1 else original(*arguments, **options)

        out = self.root / "out"
        out.mkdir()
        with mock.patch.object(documents, "redact_geometry", first_pass_misses):
            documents.redact_pdf(self.source, out / "out.pdf", Rules(), TESSDATA)
        self.assertEqual(sum(scan_tree(out, [Value("TELEFON", PHONE)], TESSDATA).values()), 0)

    def test_value_that_stays_holds_the_file(self):
        with mock.patch.object(documents, "redact_geometry", lambda *arguments, **options: []):
            with self.assertRaises(ValueError) as caught:
                documents.redact_pdf(self.source, self.root / "out.pdf", Rules(), TESSDATA)
        self.assertEqual(reason_code(caught.exception), "pdf_residual_data")


if __name__ == "__main__":
    unittest.main()
