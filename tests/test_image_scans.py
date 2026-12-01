"""Standalone GIF and WEBP on input: recognized by content and redacted frame by frame like a TIFF scan."""
import io
import os
import tempfile
import unittest
from pathlib import Path

import pymupdf as pdf
from PIL import Image

from anonymizer import formats
from anonymizer.batch import process_folders
from anonymizer.leaks import Value, scan_tree

TESSDATA = os.environ.get("SPISREDAKT_TEST_TESSDATA")
EMAIL, PHONE = "novak.test@example.test", "777 123 456"


def frame(text):
    with pdf.open() as sample:
        page = sample.new_page(width=430, height=90)
        page.insert_text((40, 50), text, fontsize=22)
        pixmap = page.get_pixmap(dpi=240)
    return Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)


def animation(kind, texts):
    frames = [frame(text) for text in texts]
    stream = io.BytesIO()
    frames[0].save(stream, kind, save_all=True, append_images=frames[1:], **({"lossless": True} if kind == "WEBP" else {}))
    return stream.getvalue()


class ImageScanTests(unittest.TestCase):
    def test_identified_by_content(self):
        self.assertEqual(formats.identify(animation("GIF", ["x"]), ".bin"), ".gif")
        self.assertEqual(formats.identify(animation("WEBP", ["x"]), ".bin"), ".webp")
        self.assertEqual(formats.output_suffix(".webp"), ".pdf")

    @unittest.skipUnless(TESSDATA, "Chybí testovací jazyková data.")
    def test_every_frame_is_redacted(self):
        for kind in ("GIF", "WEBP"):
            with tempfile.TemporaryDirectory() as folder:
                source, target = Path(folder, "in"), Path(folder, "out")
                source.mkdir()
                target.mkdir()
                (source / f"sken.{kind.lower()}").write_bytes(animation(kind, [f"E-mail: {EMAIL}", f"Tel.: {PHONE}"]))
                [(_, destination, reason)] = list(process_folders(source, target, TESSDATA))
                self.assertIsNotNone(destination, reason)
                self.assertEqual(destination.suffix, ".pdf")
                with pdf.open(destination) as document:
                    self.assertEqual(document.page_count, 2)
                counts = scan_tree(target, [Value("EMAIL", EMAIL), Value("TELEFON", PHONE)], TESSDATA)
                self.assertEqual(sum(counts.values()), 0, kind)


if __name__ == "__main__":
    unittest.main()
