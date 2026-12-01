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
    [("www.priklad-firma.cz", "WEB")],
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
    [("Jan Novák", "OSOBA"), ("Kolíně", "ADRESA")],
    [("Petr Dvořák", "OSOBA"), ("Marie Králová", "OSOBA")],
    [("Ján Kováč, bytom Hlavná 12, Košice.", "OSOBNI_UDAJ")],
    [("ALFA Stavby s.r.o.", "ORGANIZACE")],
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
        for kind in ("SPZ", "VIN", "DS", "WEB"):
            self.assertIn(markdown.SHORT[kind], legend)

    def test_company_followed_by_text(self):
        cases = {"Žalobce ALFA Stavby s.r.o. podal žalobu.": "ALFA Stavby s.r.o.",
                 "Povinná společnost Beta Logistik a.s. nezaplatila.": "Beta Logistik a.s.",
                 "Podle smlouvy Gama & Syn spol. s r. o. dodala zboží.": "Gama & Syn spol. s r. o.",
                 "Oprávněná Delta 21 s.r.o. navrhla exekuci.": "Delta 21 s.r.o.",
                 "Plátce mzdy Beta Logistik, a.s., sdělil výši mzdy.": "Beta Logistik, a.s.",
                 "Zaměstnavatel KOVÁŘ Servis, s.r.o. sdělil výši mzdy.": "KOVÁŘ Servis, s.r.o."}
        for sentence, name in cases.items():
            found = [(sentence[item.start:item.end], item.kind) for item in Rules().find(sentence)]
            self.assertEqual(found, [(name, "ORGANIZACE")], sentence)
        self.assertEqual(Rules().find("Podle § 3 o.s.ř. a dále."), [])

    def test_town_alone_after_living_cue(self):
        cases = {"Žalovaný bydlí v Kolíně.": "Kolíně",
                 "Povinný se zdržuje v Hradci Králové u matky.": "Hradci Králové",
                 "Momentálně bydlím v Berouně, poštu si vyzvedávám jinde.": "Berouně",
                 "Povinná je trvale hlášena ve Zlíně.": "Zlíně",
                 "Žalovaná, bytem Kolín, se nedostavila.": "Kolín"}
        for sentence, town in cases.items():
            found = [(sentence[item.start:item.end], item.kind) for item in Rules().find(sentence)]
            self.assertEqual(found, [(town, "ADRESA")], sentence)
        for sentence in ("Povinný v nemovitosti nebydlí.", "Okresní soud v Kolíně rozhodl.", "Bydlí v nájmu."):
            self.assertEqual(Rules().find(sentence), [], sentence)

    def test_company_is_learned_across_texts(self):
        rules = Rules()
        sentences = ["Oprávněná ALFA Stavby s.r.o., IČO 12345678.", "Firma ALFA Stavby dodala zboží.",
                     "Smlouva s ALFA Stavbou byla zrušena.", "Společnost ALFA potvrdila převzetí.",
                     "proti povinné Beta Logistik a.s., se sídlem jinde", "Beta Logistik nezaplatila."]
        expected = [[("ALFA Stavby s.r.o.", "ORGANIZACE"), ("12345678", "ICO")], [("ALFA Stavby", "ORGANIZACE")],
                    [("ALFA Stavbou", "ORGANIZACE")], [("ALFA", "ORGANIZACE")],
                    [("Beta Logistik a.s.", "ORGANIZACE")], [("Beta Logistik", "ORGANIZACE")]]
        for sentence, wanted in zip(sentences, expected):
            found = [(sentence[item.start:item.end], item.kind) for item in rules.find(sentence)]
            self.assertEqual(found, wanted, sentence)
        self.assertEqual(rules.find("alfa a beta logistik"), [])
        rules = Rules()
        first, second = rules.replace(sentences[0])[0], rules.replace(sentences[1])[0]
        self.assertEqual(first.split(",")[0].split()[-1], second.split()[1])

    def test_bare_plate_and_plate_columns(self):
        from anonymizer.czech import column_kind
        for sentence, plate in (("Vozidlo 4L3 3702 je zapsáno.", "4L3 3702"), ("Značka 8P13531 vozidla.", "8P13531")):
            self.assertEqual([(sentence[item.start:item.end], item.kind) for item in Rules().find(sentence)],
                             [(plate, "SPZ")], sentence)
        for sentence in ("Věc 120 EX 1234/24 a 1AB 2345/2020.", "Podle zákona č. 120/2001 Sb. a 1A 2345."):
            self.assertEqual([item.kind for item in Rules().find(sentence) if item.kind == "SPZ"], [], sentence)
        self.assertEqual([column_kind(header) for header in ("RZ", "Registrační značka", "Nar. / IČO")],
                         ["SPZ", "SPZ", "NAROZENI"])

    def test_address_blocks_postcodes_and_parts(self):
        cases = {
            "bytem K Lesu 730/3a, Beroun-Město, 266 01 Beroun, k uspokojení": ["K Lesu 730/3a, Beroun-Město, 266 01 Beroun"],
            "advokáta se sídlem jinde, 284 01 Kutná Hora, ev. č. ČAK 1": ["284 01 Kutná Hora"],
            "Lipová 1475/14c\n586 01 Jihlava\nVÝZVA KE SPLNĚNÍ": ["Lipová 1475/14c\n586 01 Jihlava"],
            "U Rybníka 214/26c\nKročehlavy\n272 01 Kladno\nŽaloba o zaplacení": ["U Rybníka 214/26c\nKročehlavy\n272 01 Kladno"],
            "svědka, bytem Výstavní 12 – Žabovřesky, tel. neuveden": ["Výstavní 12 – Žabovřesky"],
            "Součástí je stavba: Vrdy, č. p. 62, rod. dům": ["Vrdy, č. p. 62"],
            "Katastrální území: Pardubice": ["Pardubice"],
            "Exekutorský úřad Jihlava, Jungmannova 1839/14, 586 01 Jihlava": ["Jungmannova 1839/14, 586 01 Jihlava"],
            "Exekutorský úřad Praha 5\nNa Rohu 12, 150 00 Praha 5": ["Na Rohu 12, 150 00 Praha 5"],
            "zapsáno na LV č. 2103 pro katastrální\nuzemí Beroun, u Katastrálního úřadu": ["Beroun"],
            "Lipova 1475/14c, 586.01 Jihlava\nB Nemovitosti": ["Lipova 1475/14c, 586.01 Jihlava"],
            "se sídlem Na Rohu 5, Kolín II, 280 02 Kolín, ve výši": ["Na Rohu 5, Kolín II, 280 02 Kolín"],
        }
        for sentence, wanted in cases.items():
            found = [sentence[item.start:item.end] for item in Rules().find(sentence) if item.kind == "ADRESA"]
            self.assertEqual(found, wanted, sentence)
        for sentence in ("Částka 125 430,50 Kč a 12 345 Kč.", "Okresní soud v Kolíně, dne 12. 3. 2024.",
                         "Podle zákona č. 120/2001 Sb. a 280 02 Kč."):
            self.assertEqual([item.kind for item in Rules().find(sentence) if item.kind == "ADRESA"], [], sentence)

    def test_address_parts_are_learned_across_paragraphs(self):
        rules = Rules()
        rules.find("Žalovaný Jan Novák, bytem\nK Lesu 730/3a\nBeroun-Město\n266 01 Beroun\nŽaloba o zaplacení")
        for paragraph, part in (("K Lesu 730/3a", "K Lesu 730/3a"), ("Beroun-Město", "Beroun-Město")):
            self.assertEqual([(paragraph[item.start:item.end], item.kind) for item in rules.find(paragraph)],
                             [(part, "ADRESA")], paragraph)
        # The town after the PSČ is not learned: it also names courts and offices.
        self.assertEqual(rules.find("Beroun"), [])
        rules.find("Doručujte na adresu Praha 5, Vás žádáme.")
        self.assertEqual(rules.find("Exekutorský úřad Praha 5"), [])

    def test_more_birth_forms_and_column_headers(self):
        from anonymizer.czech import column_kind
        for sentence, date in (("narozena 3. 4. 1985 v Kolíně", "3. 4. 1985"), ("narozený/á: 3. 4. 1985", "3. 4. 1985"),
                               ("narozen(a) 3. dubna 1985", "3. dubna 1985")):
            self.assertEqual([(sentence[item.start:item.end], item.kind) for item in Rules().find(sentence)],
                             [(date, "NAROZENI")], sentence)
        headers = {"Narozen(a)": "NAROZENI", "Trvalé bydliště": "ADRESA", "Povinný": "OSOBA",
                   "Dlužník": "OSOBA", "Jméno povinného": "OSOBA", "Bankovní účet": "UCET"}
        self.assertEqual({header: column_kind(header) for header in headers}, headers)

    def test_many_learned_addresses_stay_fast(self):
        import time
        rules = Rules()
        for number in range(2000):
            rules.learn_address(f"Ulice{number} {100 + number}/{number % 9 + 1}, 280 02 Kolín")
        sentence = "Povinný zaplatí částku 12 000 Kč do 15 dnů od doručení."
        started = time.perf_counter()
        for _ in range(300):
            rules.find(sentence)
        self.assertLess(time.perf_counter() - started, 1.0)

    def test_web_address_is_skipped_in_technical_strings(self):
        rules = Rules()
        self.assertEqual([item.kind for item in rules.find("Podrobnosti: https://exekutor-vzor.cz/spis")], ["WEB"])
        for text in ("http://schemas.openxmlformats.org/officeDocument/2006/relationships", "example.test"):
            self.assertEqual(rules.find(text, generic=False), [], text)

    def test_font_names_do_not_hold_a_docx(self):
        import tempfile
        from docx import Document
        from anonymizer.batch import process_folders
        with tempfile.TemporaryDirectory() as folder:
            source, target = Path(folder, "in"), Path(folder, "out")
            source.mkdir()
            target.mkdir()
            document = Document()
            document.styles["Normal"].font.name = "Times New Roman"
            document.add_paragraph("Žalobce Roman Novák podal žalobu. Roman Novák souhlasí.")
            document.save(source / "font.docx")
            [(_, destination, reason)] = list(process_folders(source, target))
            self.assertIsNotNone(destination, reason)
            self.assertNotIn("Novák", " ".join(paragraph.text for paragraph in Document(destination).paragraphs))

    def test_docx_with_web_address_is_released(self):
        import tempfile
        from docx import Document
        from anonymizer.batch import process_folders
        with tempfile.TemporaryDirectory() as folder:
            source, target = Path(folder, "in"), Path(folder, "out")
            source.mkdir()
            target.mkdir()
            document = Document()
            document.add_paragraph("Více na www.exekutor-vzor.cz a podatelna@example.test.")
            document.save(source / "web.docx")
            [(_, destination, reason)] = list(process_folders(source, target))
            self.assertIsNotNone(destination, reason)
            text = " ".join(paragraph.text for paragraph in Document(destination).paragraphs)
            self.assertNotIn("exekutor-vzor", text)
            self.assertNotIn("podatelna", text)


if __name__ == "__main__":
    unittest.main()
