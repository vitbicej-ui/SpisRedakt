"""Measure the anonymizer on the frozen Czech evaluation corpus (eval_cs/corpus/<split>).

Every case folder of the split is processed as one batch (anonymized copies). Then every
released document is read in all its layers (with OCR for scans) and compared with the
manifest. Prints only counts by kind, never a value:

- recall by kind (share of occurrences that no longer appear in the output),
- share of protected text (courts, laws, amounts...) that was hidden although it must stay,
- share of released documents and share of documents released without any leak of a
  natural person's identifier (a held document counts as a failure).

Usage: python scripts/evaluate_cs.py dev|test [--tessdata FOLDER] [--per-doc]
``--per-doc`` (dev only) also prints file name, format and leaked kinds of each document.
"""
import argparse
import collections
import concurrent.futures
import json
import os
import re
import sys
import tempfile
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from anonymizer.batch import process_folders  # noqa: E402
import pymupdf  # noqa: E402
from anonymizer.leaks import OCR_PIXELS, _ocr, layers  # noqa: E402
from anonymizer.reasons import reason_code  # noqa: E402

# Kinds compared character by character (separators between characters may vary or vanish).
NUMERIC = {"RC", "NAROZENI", "TELEFON", "UCET", "IBAN", "ICO", "DIC", "DOKLAD", "SPZ", "VIN", "DS"}
# Kinds whose capitalization tells a name from an ordinary word (Liška vs. liška).
CASED = {"JMENO", "FIRMA", "PROTECTED"}
THRESHOLDS = {"JMENO": 97, "ADRESA": 97, "RC": 99, "NAROZENI": 99, "UCET": 99, "IBAN": 99, "TELEFON": 99,
              "EMAIL": 99, "DOKLAD": 99}


def fold(text):
    text = unicodedata.normalize("NFKD", text.replace("\xa0", " "))
    return "".join(char for char in text if not unicodedata.combining(char))


def pattern(part, kind):
    folded = fold(part)
    if kind in NUMERIC:
        chars = [char for char in folded if char.isalnum()]
        if kind == "TELEFON":
            chars = [char for char in chars if char.isdigit()][-9:]
        body = r"[\s./\-]*".join(map(re.escape, chars))
        return re.compile(rf"(?<![0-9A-Za-z]){body}(?![0-9A-Za-z])", re.I)
    tokens = re.findall(r"\w+", folded)
    body = r"[\W_]*".join(map(re.escape, tokens))
    if kind in CASED:
        upper = r"[\W_]*".join(re.escape(token.upper()) for token in tokens)
        return re.compile(rf"(?<!\w)(?:{body}|{upper})(?!\w)")
    return re.compile(rf"(?<!\w){body}(?!\w)", re.I)


def read(path, tessdata):
    return fold("\n".join(layers(path, tessdata)))


def raster(path):
    """True for a PDF output without any text layer (its text can only be read by OCR)."""
    if Path(path).suffix.lower() != ".pdf":
        return False
    with pymupdf.open(path) as document:
        return not any(page.get_text().strip() for page in document)


def read_ocr(path, tessdata):
    """Source PDF read the same way as a rasterized output: by OCR only, so OCR errors cancel out."""
    with pymupdf.open(path) as document:
        pages = [_ocr(page.get_pixmap(dpi=min(300, int(72 * (OCR_PIXELS / max(1, page.rect.width * page.rect.height))
                                                      ** 0.5))), tessdata) for page in document]
    return fold("\n".join(pages))


def evaluate(document, source_text, output_text, totals):
    """Add one released document to ``totals``; return the leaked kinds of natural persons."""
    protected = collections.Counter(document["protected"])
    for text, wanted in protected.items():
        found = pattern(text, "PROTECTED")
        present = min(wanted, len(found.findall(source_text)))
        kept = min(present, len(found.findall(output_text)))
        totals["protected"] += present
        totals["protected_hidden"] += present - kept
        totals["protected_unverifiable"] += wanted - present
        # A city in a court name is not a leaked address.
        source_text, output_text = found.sub(" | ", source_text), found.sub(" | ", output_text)
    budget = {}
    for item in document["sensitive"]:
        for part in item["parts"]:
            key = (item["kind"], part)
            if key not in budget:
                found = pattern(part, item["kind"])
                wanted = sum(part in other["parts"] for other in document["sensitive"] if other["kind"] == item["kind"])
                present = min(wanted, len(found.findall(source_text)))
                budget[key] = [min(present, len(found.findall(output_text))), present]
    leaked = collections.Counter()
    for item in document["sensitive"]:
        kind = item["kind"] if item["person"] else f"PO:{item['kind']}"
        checked = False
        hit = False
        for part in item["parts"]:
            leaks, present = budget[(item["kind"], part)]
            if present > 0:
                checked = True
                budget[(item["kind"], part)][1] -= 1
                if leaks > 0:
                    budget[(item["kind"], part)][0] -= 1
                    hit = True
        if not checked:
            totals["unverifiable"][kind] += 1
            continue
        totals["items"][kind] += 1
        if hit:
            totals["leaked"][kind] += 1
            if item["person"]:
                leaked[item["kind"]] += 1
    return leaked


def new_totals():
    return dict(items=collections.Counter(), leaked=collections.Counter(), unverifiable=collections.Counter(),
                protected=0, protected_hidden=0, protected_unverifiable=0)


def run_case(corpus, case, documents, tessdata):
    """Process one case folder as a batch; return its totals and {file: (held code or None, leaked kinds)}."""
    totals, results = new_totals(), {}
    with tempfile.TemporaryDirectory(prefix="SpisRedakt-eval-") as folder:
        outputs = {Path(source).resolve(): (destination, reason)
                   for source, destination, reason in process_folders(corpus / case, folder, tessdata)}
        for document in documents:
            source = (corpus / document["file"]).resolve()
            destination, reason = outputs.get(source, (None, ""))
            if destination is None:
                results[document["file"]] = (reason_code(reason) if reason else "skipped", None)
                continue
            original = (read_ocr(source, tessdata) if tessdata and source.suffix.lower() == ".pdf" and raster(destination)
                        else read(source, tessdata))
            leaked = evaluate(document, original, read(destination, tessdata), totals)
            results[document["file"]] = (None, leaked)
    return totals, results


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("split", choices=("dev", "test"))
    parser.add_argument("--tessdata", default=os.environ.get("SPISREDAKT_TEST_TESSDATA") or str(ROOT / "tessdata"))
    parser.add_argument("--corpus", default=str(ROOT / "eval_cs" / "corpus"))
    parser.add_argument("--per-doc", action="store_true")
    arguments = parser.parse_args()
    if arguments.per_doc and arguments.split == "test":
        parser.error("Testovací část se vyhodnocuje jen souhrnně.")
    sys.stdout.reconfigure(encoding="utf-8")
    corpus = Path(arguments.corpus) / arguments.split
    manifest = json.loads((corpus / "manifest.json").read_text(encoding="utf-8"))
    documents = manifest["documents"]
    cases = sorted({document["case"] for document in documents})
    totals = new_totals()
    rows = {}
    with concurrent.futures.ProcessPoolExecutor(max_workers=min(len(cases), os.cpu_count() or 1)) as pool:
        jobs = [pool.submit(run_case, corpus, case, [d for d in documents if d["case"] == case], arguments.tessdata)
                for case in cases]
        for job in jobs:
            part, results = job.result()
            for key in ("items", "leaked", "unverifiable"):
                totals[key].update(part[key])
            for key in ("protected", "protected_hidden", "protected_unverifiable"):
                totals[key] += part[key]
            rows.update(results)
    released = clean = 0
    held = collections.Counter()
    by_format = collections.defaultdict(lambda: [0, 0, 0])
    for document in documents:
        code, leaked = rows[document["file"]]
        row = by_format[document["format"]]
        row[0] += 1
        if code is not None:
            held[code] += 1
            if arguments.per_doc:
                print(f"{document['file']} {document['format']} ZADRŽENO {code}")
            continue
        released += 1
        row[1] += 1
        if not leaked:
            clean += 1
            row[2] += 1
        if arguments.per_doc:
            kinds = " ".join(f"{kind}:{count}" for kind, count in sorted(leaked.items())) or "OK"
            print(f"{document['file']} {document['format']} {kinds}")
    total = len(documents)
    print(f"Dokumentů: {total}")
    print(f"Vydáno: {released}/{total} ({100 * released / total:.1f} %)")
    print(f"Vydáno bez úniku: {clean}/{total} ({100 * clean / total:.1f} %)  [kritérium ≥ 90 %]")
    for code, count in sorted(held.items()):
        print(f"  zadrženo, kód {code}: {count}")
    print("Formát: dokumentů / vydáno / bez úniku")
    for name, (count, out, ok) in sorted(by_format.items()):
        print(f"  {name}: {count} / {out} / {ok}")
    print("Recall podle druhu (jen vydané dokumenty; PO: = právnické osoby):")
    for kind in sorted(totals["items"], key=lambda kind: (kind.startswith("PO:"), kind)):
        items, leaked = totals["items"][kind], totals["leaked"][kind]
        limit = f"  [práh {THRESHOLDS[kind]} %]" if kind in THRESHOLDS else ""
        print(f"  {kind}: {100 * (items - leaked) / items:.1f} % ({leaked} únik z {items}){limit}")
    hidden, protected = totals["protected_hidden"], totals["protected"]
    share = 100 * hidden / protected if protected else 0.0
    print(f"Zbytečně skrytý chráněný text: {share:.1f} % ({hidden} z {protected})  [práh ≤ 5 %]")
    unverifiable = sum(totals["unverifiable"].values()) + totals["protected_unverifiable"]
    print(f"Neověřitelné výskyty (ve vstupu nenalezeny, např. chybou OCR): {unverifiable}")


if __name__ == "__main__":
    main()
