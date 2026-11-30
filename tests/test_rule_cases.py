"""The short sentences of synthetic_spis.RULE_CASES: which kind of value the rules find in each one."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import synthetic_spis  # noqa: E402
from anonymizer.rules import Rules  # noqa: E402

# One entry per sentence: (found text, kind). "-" in the snapshot means nothing is found.
EXPECTED = [
    [("1AB 2345", "SPZ")],
    [("WVWZZZ1JZXW000001", "VIN")],
    [],  # WEB is not ported yet (needs generic=False for technical strings), see STATUS.md
    [("abc1234", "DS")],
    [("123456789/0100", "UCET")],
    [("SK31 1200 0000 1987 4263 7541", "IBAN")],
    [("SK2020123456", "DIC")],
    [("+421 905 123 456", "TELEFON")],
    [("AB123456", "DOKLAD")],
    [("12345678", "ICO")],
    [("850314/1237", "RC"), ("8503141237", "RC")],
    [("850314/1234", "RC")],
    [("19-2000145399/0800", "UCET")],
    [("Jan Novák", "OSOBA")],
    [("Petr Dvořák", "OSOBA"), ("Marie Králová", "OSOBA")],
    [("Ján Kováč, bytom Hlavná 12, Košice.", "OSOBNI_UDAJ")],
    [("ALFA Stavby", "OSOBA")],
]


class RuleCaseTests(unittest.TestCase):
    def test_every_sentence(self):
        self.assertEqual(len(EXPECTED), len(synthetic_spis.RULE_CASES))
        for sentence, expected in zip(synthetic_spis.RULE_CASES, EXPECTED):
            found = [(sentence[item.start:item.end], item.kind) for item in Rules().find(sentence)]
            self.assertEqual(found, expected, sentence)

    def test_lowercase_words_are_no_plate_or_document(self):
        for text in ("na rz 1ab 2345 se nic nenašlo", "vin wvwzzz1jzxw000001"):
            self.assertEqual(Rules().find(text), [], text)

    def test_labels_of_new_kinds_have_a_legend(self):
        from anonymizer import markdown
        legend = {short for short, _ in markdown.LEGEND}
        for kind in ("SPZ", "VIN", "DS"):
            self.assertIn(markdown.SHORT[kind], legend)


if __name__ == "__main__":
    unittest.main()
