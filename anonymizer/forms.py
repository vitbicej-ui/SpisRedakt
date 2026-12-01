"""Czech personal-data forms (criminal-record extract and alike), handled by position.

The value of a field is whatever sits beside or below its label, so the whole row band of every
recognised label is blacked out except the label itself. Only coordinates matter, not reading order.
"""
import re
import unicodedata
from dataclasses import dataclass
from statistics import median

import pymupdf as pdf

PHRASES = {
    "jmeno": "jmeno", "prijmeni": "prijmeni", "jmeno a prijmeni": "prijmeni", "rodne prijmeni": "rodne prijmeni",
    "datum narozeni": "narozeni", "misto narozeni": "misto", "stat narozeni": "misto",
    "statni obcanstvi": "obcanstvi", "statni prislusnost": "obcanstvi", "rodne cislo": "rc",
    "cislo dokladu": "doklad", "cislo dokladu totoznosti": "doklad", "druh a cislo dokladu totoznosti": "doklad",
    "cislo op": "doklad", "cislo obcanskeho prukazu": "doklad", "cislo pasu": "doklad",
    "pohlavi": "pohlavi", "cislo zadosti": "zadost",
}
LABELS = sorted((phrase.split() for phrase in PHRASES), key=len, reverse=True)
DENSITY = 6     # an untitled page with this many different personal fields is a register page
TITLE = re.compile(r"vypis\s+z\s+(?:evidence\s+)?rejstrik\w*\s+trest\w*")
LABEL_TEXT = re.compile(r"(?<!\w)(?:" + "|".join(r"\s+".join(map(re.escape, p)) for p in LABELS) + r")\s*:")


def fold(text):
    return "".join(c for c in unicodedata.normalize("NFD", text.casefold()) if not unicodedata.combining(c))


def register_text(text):
    """True for plain text that looks like a Czech register extract: title with a field label, or many labels."""
    folded = fold(text)
    found = {PHRASES[" ".join(m.group(0).rstrip(": \t\n").split())] for m in LABEL_TEXT.finditer(folded)}
    return bool(found) and bool(TITLE.search(folded)) or len(found) >= DENSITY


@dataclass
class Word:
    text: str
    rect: pdf.Rect          # pixel coordinates of the rendered page

    @property
    def plain(self):
        return re.sub(r"^\W+|\W+$", "", fold(self.text))


@dataclass
class Label:
    phrase: str
    rect: pdf.Rect
    words: list


def page_words(text, boxes, matrix):
    """Words with pixel rectangles from the character geometry of one text source."""
    words, chars, state = [], [], None

    def flush():
        if chars:
            rect = pdf.Rect()
            for _, box in chars:
                rect |= box
            words.append(Word("".join(char for char, _ in chars), rect))
            chars.clear()

    for char, entry in zip(text, boxes):
        if entry is None or char.isspace():
            flush()
            continue
        line, box = entry
        box = pdf.Rect(box) * matrix
        box.normalize()
        if chars and (line != state or box.x0 - chars[-1][1].x1 > 0.7 * max(box.height, 1)):
            flush()
        state = line
        chars.append((char, box))
    flush()
    return [word for word in words if not word.rect.is_empty]


def rows_of(words):
    rows = []
    for word in sorted(words, key=lambda item: (item.rect.y0 + item.rect.y1) / 2):
        centre = (word.rect.y0 + word.rect.y1) / 2
        if rows and abs(centre - rows[-1][0]) <= 0.5 * max(word.rect.height, rows[-1][1]):
            rows[-1][2].append(word)
        else:
            rows.append([centre, word.rect.height, [word]])
    return [sorted(row[2], key=lambda item: item.rect.x0) for row in rows]


def similar(word, token):
    """Equal, or one letter off in a longer word (OCR); short words must match exactly."""
    limit = 0 if len(token) <= 4 else 1
    if abs(len(word) - len(token)) > limit:
        return False
    previous = list(range(len(token) + 1))
    for row, a in enumerate(word, 1):
        current = [row]
        for column, b in enumerate(token, 1):
            current.append(min(previous[column] + 1, current[-1] + 1, previous[column - 1] + (a != b)))
        previous = current
    return previous[-1] <= limit


def find_labels(words):
    """Field labels that stand as labels (colon or isolated cell), not words of a sentence."""
    labels = []
    for row in rows_of(words):
        index = 0
        while index < len(row):
            height = max(row[index].rect.height, 1)
            for phrase in LABELS:
                part = row[index:index + len(phrase)]
                if len(part) != len(phrase) or not all(similar(w.plain, t) for w, t in zip(part, phrase)):
                    continue
                if any(right.rect.x0 - left.rect.x1 > 1.5 * height for left, right in zip(part, part[1:])):
                    continue
                following = row[index + len(phrase)] if index + len(phrase) < len(row) else None
                colon = part[-1].text.rstrip().endswith(":") or (following is not None and following.text.strip() == ":")
                apart_before = index == 0 or part[0].rect.x0 - row[index - 1].rect.x1 > height
                apart_after = following is None or following.rect.x0 - part[-1].rect.x1 > height
                if not (colon or (apart_before and apart_after)):
                    continue
                rect = pdf.Rect()
                for word in part:
                    rect |= word.rect
                labels.append(Label(" ".join(phrase), rect, part))
                index += len(phrase) - 1
                break
            index += 1
    return labels


def fields(labels):
    return {PHRASES[label.phrase] for label in labels}


def bands(labels):
    """Horizontal bands (top, bottom, labels): from a label row to the next one holds the values."""
    rows = []
    for label in sorted(labels, key=lambda item: item.rect.y0):
        if rows and label.rect.y0 < rows[-1][0].rect.y0 + 0.6 * rows[-1][0].rect.height:
            rows[-1].append(label)
        else:
            rows.append([label])
    height = median(label.rect.height for label in labels)
    tops = [min(label.rect.y0 for label in row) - 0.25 * height for row in rows]
    gaps = [later - earlier for earlier, later in zip(tops, tops[1:]) if later - earlier < 8 * height]
    pitch = max(median(gaps) if gaps else 0, 2.6 * height)
    result = []
    for number, row in enumerate(rows):
        last = number + 1 == len(rows) or tops[number + 1] - tops[number] > 1.8 * pitch
        result.append((tops[number], tops[number] + pitch if last else tops[number + 1], row))
    return result


def band_areas(labels, width):
    """Rectangles to black out: every band in full page width, minus the labels."""
    areas = []
    for top, bottom, row in bands(labels) if labels else ():
        edge = 0
        for label in sorted(row, key=lambda item: item.rect.x0):
            keep = label.rect
            if keep.x0 > edge:
                areas.append(pdf.Rect(edge, top, keep.x0, bottom))
            left, right = max(keep.x0, edge), max(keep.x1, edge)
            if keep.y0 - top >= 3:
                areas.append(pdf.Rect(left, top, right, keep.y0))
            if bottom - keep.y1 >= 3:
                areas.append(pdf.Rect(left, keep.y1, right, bottom))
            edge = right
        if width > edge:
            areas.append(pdf.Rect(edge, top, width, bottom))
    return [area for area in areas if area.width >= 1 and area.height >= 1]


def values(labels, words):
    """Words lying in the bands that are not labels, ignoring OCR specks: the personal values themselves."""
    kept = {id(word) for label in labels for word in label.words}
    return [word for top, bottom, _ in (bands(labels) if labels else ()) for word in words
            if top <= (word.rect.y0 + word.rect.y1) / 2 <= bottom and id(word) not in kept
            and sum(c.isalnum() for c in word.text) >= 2]
