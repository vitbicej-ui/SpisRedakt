"""Embedded TIFF, GIF and WEBP in Office: every frame is redacted and the metadata is dropped."""
import os
import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import pymupdf as pdf
from PIL import Image

from anonymizer import office
from anonymizer.documents import recognize_image
from anonymizer.office import redact_office
from anonymizer.rules import Rules

TESSDATA = os.environ.get("SPISREDAKT_TEST_TESSDATA")
SECRET = b"SECRETMETA"
MAIN = {".docx": "word/document.xml", ".xlsx": "xl/workbook.xml", ".pptx": "ppt/presentation.xml"}
FOLDER = {".docx": "word", ".xlsx": "xl", ".pptx": "ppt"}
EMAIL, PHONE = "novak.test@example.test", "777 123 456"


def frame(text):
    with pdf.open() as sample:
        page = sample.new_page(width=430, height=90)
        page.insert_text((40, 50), text, fontsize=22)
        pixmap = page.get_pixmap(dpi=240)
    return Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)


def image_bytes(kind, frames):
    output = BytesIO()
    first, rest = frames[0], frames[1:]
    if kind == "TIFF":
        exif = Image.Exif()
        exif[270] = SECRET.decode()
        first.save(output, kind, save_all=True, append_images=rest, tiffinfo=exif)
    elif kind == "GIF":
        first.save(output, kind, save_all=True, append_images=rest, comment=SECRET, duration=[200, 300][:len(frames)] + [100] * (len(frames) - 2), loop=3)
    else:
        exif = Image.Exif()
        exif[270] = SECRET.decode()
        first.save(output, kind, save_all=True, append_images=rest, lossless=True, duration=[200, 300][:len(frames)] + [100] * (len(frames) - 2),
                   exif=exif.tobytes(), xmp=b"<x>" + SECRET + b"</x>", icc_profile=SECRET + b"\0" * 120)
    return output.getvalue()


def package(path, suffix, name, data):
    with ZipFile(path, "w") as archive:
        archive.writestr(MAIN[suffix], "<root/>")
        archive.writestr(f"{FOLDER[suffix]}/media/{name}", data)


@unittest.skipUnless(TESSDATA, "Chybí testovací jazyková data.")
class EmbeddedFrameTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def run_case(self, suffix, kind, extension):
        source, target = self.root / f"in{suffix}", self.root / f"out{suffix}"
        name = f"obraz.{extension}"
        package(source, suffix, name, image_bytes(kind, [frame(EMAIL), frame("tel. " + PHONE)]))
        redact_office(source, target, Rules(), TESSDATA)
        with ZipFile(target) as archive:
            self.assertEqual([n for n in archive.namelist() if "/media/" in n], [f"{FOLDER[suffix]}/media/{name}"])
            return archive.read(f"{FOLDER[suffix]}/media/{name}")

    def check(self, suffix, kind, extension):
        data = self.run_case(suffix, kind, extension)
        self.assertNotIn(SECRET, data)
        with Image.open(BytesIO(data)) as image:
            self.assertEqual(image.format, kind)
            self.assertEqual(image.n_frames, 2)
            for key in ("exif", "xmp", "icc_profile", "comment"):
                self.assertNotIn(key, image.info)
            if kind == "TIFF":
                self.assertNotIn(270, image.tag_v2)
            if kind == "GIF":
                self.assertEqual(image.info.get("loop"), 3)
            for index in range(2):
                image.seek(index)
                buffer = BytesIO()
                image.convert("RGB").save(buffer, "PNG")
                text, _, _ = recognize_image(pdf.Pixmap(buffer.getvalue()), TESSDATA)
                self.assertNotIn("example.test", text)
                self.assertNotIn("123", text)

    def test_docx_tiff(self):
        self.check(".docx", "TIFF", "tif")

    def test_docx_gif(self):
        self.check(".docx", "GIF", "gif")

    def test_docx_webp(self):
        self.check(".docx", "WEBP", "webp")

    def test_xlsx_tiff(self):
        self.check(".xlsx", "TIFF", "tiff")

    def test_pptx_gif(self):
        self.check(".pptx", "GIF", "gif")

    def test_pptx_webp(self):
        self.check(".pptx", "WEBP", "webp")

    def test_text_is_really_there_before(self):
        """The check above means something only if OCR reads the inserted text from the source."""
        with Image.open(BytesIO(image_bytes("TIFF", [frame(EMAIL)]))) as image:
            buffer = BytesIO()
            image.convert("RGB").save(buffer, "PNG")
        text, _, _ = recognize_image(pdf.Pixmap(buffer.getvalue()), TESSDATA)
        self.assertIn("example.test", text)

    def test_content_must_match_extension(self):
        source = self.root / "in.docx"
        package(source, ".docx", "obraz.gif", image_bytes("TIFF", [frame(EMAIL)]))
        with self.assertRaises(ValueError):
            redact_office(source, self.root / "out.docx", Rules(), TESSDATA)

    def test_too_many_frames(self):
        tiny = [Image.new("RGB", (8, 8), (index, 0, 0)) for index in range(office.MAX_FRAMES + 1)]
        source = self.root / "in.docx"
        package(source, ".docx", "obraz.gif", image_bytes("GIF", tiny))
        with self.assertRaises(ValueError):
            redact_office(source, self.root / "out.docx", Rules(), TESSDATA)

    def test_pixel_limit(self):
        source = self.root / "in.docx"
        package(source, ".docx", "obraz.tif", image_bytes("TIFF", [frame(EMAIL)]))
        saved = office.MAX_PIXELS
        office.MAX_PIXELS = 1000
        self.addCleanup(setattr, office, "MAX_PIXELS", saved)
        with self.assertRaises(ValueError):
            redact_office(source, self.root / "out.docx", Rules(), TESSDATA)

    def test_broken_image(self):
        source = self.root / "in.docx"
        package(source, ".docx", "obraz.webp", b"RIFF\0\0\0\0WEBPbroken")
        with self.assertRaises(ValueError):
            redact_office(source, self.root / "out.docx", Rules(), TESSDATA)


if __name__ == "__main__":
    unittest.main()
