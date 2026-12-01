from pathlib import Path
import ctypes
import os
import re
import unicodedata
import xml.etree.ElementTree as ET
from zipfile import ZipFile

from docx import Document
import pymupdf as pdf

from . import forms


W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
PARTS = re.compile(r"word/(?:document|header\d+|footer\d+|footnotes|endnotes)\.xml")
OMIT = {W + name for name in ("del", "moveFrom", "drawing", "pict", "object", "txbxContent")}
MAX_PIXELS = 30_000_000


def ocr_path(folder):
    path = str(Path(folder).resolve())
    if os.name == "nt" and not path.isascii():
        short = ctypes.create_unicode_buffer(32768)
        length = ctypes.windll.kernel32.GetShortPathNameW(path, short, len(short))
        if 0 < length < len(short) and short.value.isascii():
            return short.value
        relative = os.path.relpath(path) if Path(path).drive == Path.cwd().drive else path
        if relative.isascii():
            return relative
        raise ValueError("Pro OCR vyberte složku, jejíž úplná cesta neobsahuje diakritiku.")
    return path


def visible_text(node):
    if node.tag in OMIT or node.tag == W + "p":
        return ""
    if node.tag == W + "t":
        return node.text or ""
    if node.tag in {W + "br", W + "cr", W + "tab"}:
        return " "
    return "".join(visible_text(child) for child in node)


def paragraphs(node):
    if node.tag in OMIT:
        return
    if node.tag == W + "p":
        yield "".join(visible_text(child) for child in node)
        return
    for child in node:
        yield from paragraphs(child)


def read_docx(source):
    with ZipFile(source) as archive:
        names = archive.namelist()
        if names.count("word/document.xml") != 1:
            raise ValueError("Neplatný DOCX.")
        for name in sorted(names, key=lambda item: (item != "word/document.xml", item)):
            if PARTS.fullmatch(name):
                if archive.getinfo(name).file_size > 25_000_000:
                    raise ValueError("Příliš velká část DOCX.")
                yield from paragraphs(ET.fromstring(archive.read(name)))


def redact_docx(source, destination, rules):
    output = Document()
    count = 0
    for paragraph in read_docx(source):
        replaced, matches = rules.replace(paragraph)
        output.add_paragraph(replaced)
        count += matches
    if not any(p.text.strip() for p in output.paragraphs):
        raise ValueError("DOCX nemá podporovaný text.")
    output.save(destination)
    if any(rules.find(text) for text in read_docx(destination)):
        raise ValueError("Ve výstupu zůstal detekovatelný údaj.")


def text_geometry(raw):
    text = []
    boxes = []
    line_id = 0
    for block in raw["blocks"]:
        for line in block.get("lines", ()):
            for span in line["spans"]:
                for char in span["chars"]:
                    for letter in char["c"]:
                        text.append(letter)
                        boxes.append((line_id, pdf.Rect(char["bbox"])))
            text.append("\n")
            boxes.append(None)
            line_id += 1
    return "".join(text), boxes


def is_plain_rgb(pixmap):
    # Colorspace objects are compared by identity, so ``pixmap.colorspace == pdf.csRGB`` is always false.
    return pixmap.n == 3 and not pixmap.alpha and pixmap.colorspace is not None and pixmap.colorspace.name == "DeviceRGB"


def fill_black(pixmap, area):
    """Fill ``area`` (an IRect inside the pixmap) with black; same result as ``pixmap.set_rect(area, (0, 0, 0))``.

    PyMuPDF fills a rectangle pixel by pixel in Python, which dominates the processing of a page, so an
    RGB pixmap without alpha is filled row by row instead.
    """
    if not is_plain_rgb(pixmap):
        return pixmap.set_rect(area, (0, 0, 0))
    view, width = pixmap.samples_mv, (area.x1 - area.x0) * 3
    black = bytes(width)
    for row in range(area.y0, area.y1):
        start = row * pixmap.stride + area.x0 * 3
        view[start:start + width] = black
    return True


def blackout(pixmap, rectangle, matrix):
    pixel_rect = (rectangle * matrix).irect
    pixel_rect.x0 -= 2
    pixel_rect.y0 -= 2
    pixel_rect.x1 += 2
    pixel_rect.y1 += 2
    pixel_rect &= pixmap.irect
    if pixel_rect.is_empty or not fill_black(pixmap, pixel_rect):
        raise ValueError("Oblast redakce je mimo obraz stránky.")
    return pixel_rect


HYPHEN_BREAK = re.compile(r"-\n(?=[a-z\u00e1-\u017e])")


def joined_view(text):
    """Text with words joined across hyphenated line ends and other line breaks turned into spaces.

    Returns the view and, for each of its characters, the index in ``text`` (a removed hyphen and
    line break lie between the indexes of its neighbours), so a finding can be placed on the boxes.
    """
    pieces, indexes, position = [], [], 0
    for match in HYPHEN_BREAK.finditer(text):
        pieces.append(text[position:match.start()])
        indexes.extend(range(position, match.start()))
        position = match.end()
    pieces.append(text[position:])
    indexes.extend(range(position, len(text)))
    view = "".join(pieces).replace("\n", " ")
    return view, indexes


def redact_geometry(pixmap, rules, text, geometry, transform, ocr=False):
    redacted = []
    spans = [(item.start, item.end) for item in rules.find(text, ocr=ocr)]
    if "\n" in text:
        # A name split by a hyphen at a line end, or a value that continues on the next line, is invisible
        # to a search line by line: look again at the joined text and black out the boxes of every part.
        view, indexes = joined_view(text)
        spans += [(indexes[item.start], indexes[item.end - 1] + 1) for item in rules.find(view, ocr=ocr)]
    covered = set()
    for start, end in sorted(spans):
        if (start, end) in covered:
            continue
        covered.add((start, end))
        lines = {}
        for entry in geometry[start:end]:
            if entry is not None:
                line_id, bbox = entry
                lines[line_id] = lines.get(line_id, pdf.Rect()) | bbox
        if not lines:
            raise ValueError("Nalezený údaj nelze umístit na stránku.")
        redacted.extend(blackout(pixmap, area, transform) for area in lines.values())
    return redacted


def ocr_pixmap(pixmap):
    """RGB pixmap without alpha for OCR: PyMuPDF does not read gray, indexed or transparent pixmaps.

    Transparent pixels are laid on white (they would turn black); the size stays the same, so boxes
    found on the copy fit the original pixmap.
    """
    if is_plain_rgb(pixmap):
        return pixmap
    if pixmap.colorspace is None:
        raise ValueError("Vložený obrázek nelze vykreslit.")
    if pixmap.alpha:
        with pdf.open() as sheet:
            page = sheet.new_page(width=pixmap.width, height=pixmap.height)
            page.insert_image(page.rect, pixmap=pixmap)
            pixmap = page.get_pixmap(dpi=72, colorspace=pdf.csRGB, alpha=False)
    if pixmap.colorspace != pdf.csRGB:
        pixmap = pdf.Pixmap(pdf.csRGB, pixmap)
    return pixmap


def recognize_image(pixmap, tessdata):
    if tessdata is None or not (Path(tessdata) / "ces.traineddata").is_file():
        raise ValueError("Obraz vyžaduje česká data OCR (ces.traineddata).")
    pixmap = ocr_pixmap(pixmap)
    with pdf.open("pdf", pixmap.pdfocr_tobytes(language="ces", tessdata=ocr_path(tessdata))) as recognized:
        page = recognized[0]
        text, boxes = text_geometry(page.get_text("rawdict", flags=pdf.TEXTFLAGS_RAWDICT & ~pdf.TEXT_PRESERVE_IMAGES))
        matrix = pdf.Matrix(pixmap.width / page.rect.width, pixmap.height / page.rect.height)
        return text, boxes, matrix


def blank(page):
    """True for an empty page, such as the back of a scanned sheet."""
    preview = page.get_pixmap(dpi=40, colorspace=pdf.csGRAY, annots=False, alpha=False)
    dark = sum(1 for value in preview.samples if value < 160)
    return dark <= 0.002 * preview.width * preview.height


def slovak_register(text):
    """True for text that looks like a Slovak criminal-record extract or form (never released)."""
    folded = "".join(c for c in unicodedata.normalize("NFD", text.casefold()) if not unicodedata.combining(c))
    return bool(re.search(r"regist(?:er|r[aeiu]?)\s+trestov", folded)
                or ("priezvisko" in folded and re.search(r"narodenia|ziadatel", folded)))


def fill_area(pixmap, rect):
    """Black out a pixel rectangle (clipped to the page, no margin) and return the IRect that was filled (None when nothing was)."""
    area = rect.irect & pixmap.irect
    if area.is_empty:
        return None
    fill_black(pixmap, area)
    return area


def form_areas(sources, width):
    """Pixel rectangles of the values of a Czech register form page, or None for any other page.

    Only a page titled as a register extract or dense with personal-field labels is a form page; a
    titled page where no label is found is held, because its fields cannot be located.
    """
    labelled = [forms.find_labels(forms.page_words(*source[:3])) for source in sources]
    found = set().union(*(forms.fields(labels) for labels in labelled))
    text = forms.fold("\n".join(source[0] for source in sources))
    # A title counts only as a heading (at the start of a line): a letter that cites it does not.
    if any(forms.TITLE.match(line.strip()) for line in text.split("\n")) or forms.register_text(text):
        if not found:
            raise ValueError("Výpis z rejstříku trestů nebyl vydán: na stránce nebyla nalezena osobní pole.")
    elif len(found) < forms.DENSITY:
        return None
    return [area for labels in labelled for area in forms.band_areas(labels, width)]


def recheck(pixmap, rules, tessdata, redacted, form=False):
    """Read the finished page image again by OCR, independently of what the first pass found: a value the
    rules still find (or, on a form page, any text still readable beside a field label) is blacked out
    (at most twice), and a value that stays holds the file."""
    for round_ in range(3):
        text, boxes, matrix = recognize_image(pixmap, tessdata)
        found = rules.find(text, ocr=True)
        words = forms.page_words(text, boxes, matrix) if form else []
        stray = forms.values(forms.find_labels(words), words) if form else []
        if not found and not stray:
            return
        if round_ < 2:
            if found:
                redacted.extend(redact_geometry(pixmap, rules, text, boxes, matrix, True))
            redacted.extend(filter(None, (fill_area(pixmap, word.rect) for word in stray)))
    if stray and not found:
        raise ValueError("PDF nebylo vydáno: pole formuláře zůstalo nezačerněné.")
    raise ValueError("PDF nebylo vydáno: ve výstupním obrazu zůstal čitelný údaj.")


def redact_pdf(source, destination, rules, tessdata=None, force_ocr=False):
    expected = []
    with pdf.open(source) as original, pdf.open() as output:
        # A repaired cross-reference table is common in scanner output; every page
        # is re-rendered anyway, so only password protection and emptiness stop it.
        if original.needs_pass or not len(original):
            raise ValueError("PDF je šifrované, poškozené nebo prázdné.")
        for page in original:
            # Large drawings and posters are rendered below 300 DPI to fit the pixel limit.
            dpi = min(300, int(72 * (MAX_PIXELS / max(page.rect.width * page.rect.height, 1)) ** 0.5))
            if dpi < 50:
                raise ValueError("Stránka přesahuje limit velikosti.")
            scale = pdf.Matrix(dpi / 72, dpi / 72)
            pixmap = page.get_pixmap(matrix=scale, annots=False, alpha=False)
            raw = page.get_text("rawdict", flags=pdf.TEXTFLAGS_RAWDICT & ~pdf.TEXT_PRESERVE_IMAGES)
            text, boxes = text_geometry(raw)
            matrix = page.rotation_matrix * scale
            sources = [(text, boxes, matrix, False)]
            blacked = False
            if force_ocr or page.get_image_info() or page.get_drawings() or not text.strip() or "\ufffd" in text:
                recognized = recognize_image(pixmap, tessdata)
                if recognized[0].strip():
                    sources.append((*recognized, True))
                elif not text.strip() and not blank(page):
                    # A photo, signature or unreadable scan: OCR cannot rule out
                    # personal data, so the whole page is blacked out.
                    pixmap.clear_with(0)
                    blacked = True
            if slovak_register(" ".join(source[0] for source in sources)):
                raise ValueError("Slovenský výpis nebo formulář nebyl vydán: rozložení osobních polí zatím nelze spolehlivě ověřit.")
            redacted = [pixmap.irect] if blacked else []
            areas = None if blacked else form_areas(sources, pixmap.width)
            redacted.extend(filter(None, (fill_area(pixmap, area) for area in areas or ())))
            for content, geometry, transform, ocr in sources:
                redacted.extend(redact_geometry(pixmap, rules, content, geometry, transform, ocr))
            if tessdata is not None and (Path(tessdata) / "ces.traineddata").is_file() and not blacked:
                recheck(pixmap, rules, tessdata, redacted, areas is not None)
            target = output.new_page(width=page.rect.width, height=page.rect.height)
            target.insert_image(target.rect, pixmap=pixmap, keep_proportion=False)
            expected.append(redacted)
        output.save(destination, garbage=4, deflate=True)
    validate_pdf(destination, expected)


def validate_pdf(destination, expected):
    with pdf.open(destination) as result:
        if len(result) != len(expected) or result.embfile_count() or result.get_xml_metadata():
            raise ValueError("PDF neprošlo strukturální kontrolou.")
        for page, areas in zip(result, expected, strict=True):
            images = page.get_images()
            if (page.get_text().strip() or page.get_links() or page.first_annot or page.first_widget
                    or len(images) != 1 or images[0][1]):
                raise ValueError("PDF obsahuje neočekávanou vrstvu.")
            if areas:
                image = pdf.Pixmap(result, images[0][0])
                for area in areas:
                    if any(image.color_count(clip=area, colors=True).keys() - {b"\x00\x00\x00"}):
                        raise ValueError("Výstupní obraz neobsahuje úplnou redakci.")
