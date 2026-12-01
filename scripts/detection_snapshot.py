"""Snapshot of the detection on the fixed synthetic case file (tests/synthetic_spis.py).

Writes the anonymized Markdown (only invented data) and the leak counts by kind to one text file, so
two snapshots can be compared with ``diff``. A change in the file is a change in what is detected.

Usage: python scripts/detection_snapshot.py OUTPUT.txt [--tessdata FOLDER]
"""
import argparse
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from anonymizer.batch import process_folders  # noqa: E402
from anonymizer.leaks import report, scan_tree  # noqa: E402
from anonymizer.rules import Rules  # noqa: E402
import synthetic_spis  # noqa: E402


def rule_kinds():
    """Kinds that the rules find in each short sentence of synthetic_spis.RULE_CASES (a fresh Rules per sentence)."""
    lines = []
    for index, sentence in enumerate(synthetic_spis.RULE_CASES, 1):
        found = sorted({item.kind for item in Rules().find(sentence)})
        lines.append(f"{index:02d} {' '.join(found) or '-'}")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("output")
    parser.add_argument("--tessdata", default=os.environ.get("SPISREDAKT_TEST_TESSDATA") or str(ROOT / "tessdata"))
    arguments = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="SpisRedakt-snapshot-") as folder:
        root = Path(folder)
        source, target = root / "in", root / "out"
        source.mkdir()
        target.mkdir()
        values = synthetic_spis.build_spis(source / "spis.zip")
        results = list(process_folders(source, target, arguments.tessdata, markdown=True))
        released = sum(1 for result in results if result[1] is not None)
        text = target.rglob("spis_anonymizovano*.md")
        markdown = "\n".join(path.read_text(encoding="utf-8") for path in sorted(text))
        Path(arguments.output).write_text(
            f"# vydáno {released} z {len(results)}\n# úniky\n{report(scan_tree(target, values, arguments.tessdata))}\n"
            f"# pravidla na větách\n{rule_kinds()}\n# markdown\n{markdown}\n", encoding="utf-8")


if __name__ == "__main__":
    main()
