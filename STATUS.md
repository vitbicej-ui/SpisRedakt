# Stav vývoje SpisRedakt

Krátký předávací list pro další session. Čti ho místo celých přepisů.

## Cíl
Offline anonymizátor celého exekučního spisu (ZIP včetně JSON, HTML, XML, Office, PDF, skenů).
Výstup musí být bezpečný pro práci v Claude nebo ChatGPT bez další kontroly člověkem.
Co nejde ověřit, se nevydá.

## Pravidla
- Pouze syntetická data. Reálné dokumenty slouží jen k pochopení rozložení a jejich údaje se nikam nepřenášejí.
- Postup je test-first (RED, pak GREEN).
- Žádné vydání: žádný build, publikace, merge ani tag. Commit se dělá jen na pokyn uživatele.
- Komunikace probíhá česky.
- Commit identita: `vitbicej-ui <vitbicej-ui@users.noreply.github.com>`.
- Malé session: čti jen úseky souborů (Grep, offset a limit), nikdy celé velké soubory ani přepisy.

## Testy
- Spouštěj přes `.venv`: `.venv/Scripts/python -m unittest tests.test_processing -q` (nebo jeden modul či třídu).
- Celou sadu spouštěj jen na konci, s `SPISREDAKT_TEST_TESSDATA=tessdata` a `QT_QPA_PLATFORM=offscreen`.

## Kde jsme (2026-11-30)

Vývoj se rozdělil na dvě nezávislé větve a jejich sloučení se ukázalo jako nezvládnutelné:

- **`main`** (verze 0.9.0, PR #4): Markdown výstup pro cloudové modely, ZIP a vnořené archivy, DOC/XLS, RTF, ODF, EML/MSG, TIFF jako sken, slovník křestních jmen, brána `leaks`. Má vlastní detekci jmen (`names.py`, `czech.py`) a vlastní zpracování slovenského výpisu (`documents.slovak_register`).
- **`position-based-forms-and-release-gate`** (tip `6406a51`, verze 0.7.0.dev0, 45 testů OK, jen lokálně): formuláře podle polohy, výstupní brána, uzel po uzlu v Office, snímky TIFF/GIF/WEBP, sledování složek.

`git merge main` do větve vedl k přibližně 27 konfliktům v 8 souborech a 47 selhávajícím testům. Obě strany totiž nezávisle přepsaly stejné věci: detekci jmen, PDF a `batch.py`. Merge byl zrušen (`git merge --abort`). Nic se neztratilo, větev `position-based-forms-and-release-gate` zůstává beze změny jako zdroj k přenosu.

**Nová strategie:** pracovní větev `port-branch-features` vychází z `main`. Funkce staré větve se přenášejí po jedné, test-first, s prošlou sadou po každém kroku. Z `main` se nic nepřepisuje, jen se doplňuje.

Výchozí stav (2026-11-30, `a691312`): celá sada **259 testů OK, 2 přeskočené**, 196 s, včetně OCR. Dávka na syntetickém spisu vydala 2 z 2 a 0 úniků.

**Reference detekce:** `python scripts/detection_snapshot.py VYSTUP.txt` zpracuje pevný syntetický spis (`tests/synthetic_spis.py`) a uloží anonymizovaný Markdown a počty úniků. Výsledek je deterministický (dvě běhy jsou shodné). Reference z `main` je `tests/snapshots/detection_main.txt`. Po každém přenosu vytvoř nový snímek a porovnej ho příkazem `diff`; změna znamená změnu detekce.

## Co přenést z větve `position-based-forms-and-release-gate`
Zdroj: `git show position-based-forms-and-release-gate:cesta` nebo `git diff main position-based-forms-and-release-gate -- cesta`.

1. **Formuláře podle polohy** (`anonymizer/forms.py`, 265 řádků) a výstupní brána v `documents.py` (`recheck`, `check_document`, `REGISTER_DENSITY`, chyby `form_field_unredacted`, `residual_data`, `form_needs_ocr`). Nahradí nebo doplní `slovak_register` z `main`. Nová hlášení patří do `reasons.py`. Testy: `tests/test_scenarios.py`, `corpus.py`, `challenge.py`, `measure.py`, `mixed.py`.
2. ~~`office.redact_nodes`~~ **hotovo** (2026-11-30): po průchodu spojeným blokem se každý uzel zpracuje zvlášť. Test `OfficeNodeTests`. Celá sada OK (2 přeskočené), snímek detekce shodný s `tests/snapshots/detection_main.txt`.
3. ~~`office.redact_frames`~~ **hotovo** (2026-11-30): vložené TIFF, GIF a WEBP v DOCX, XLSX a PPTX se zpracují po snímcích (`MAX_FRAMES` 100, `MAX_PIXELS` na snímek, ponechán výchozí limit Pillow), uloží se ve stejném formátu a pod stejným názvem a bez EXIF, XMP, ICC, komentářů a značek TIFF. Na `main` se GIF a TIFF převáděly na první snímek jako PNG a WEBP se měnil na černý obrázek. Pillow 13.0.0 je v `requirements.txt` a `THIRD-PARTY.md`; ověřený build (do dočasné složky) ho přibalil včetně `_imaging`, `_webp` a pluginů TIFF/GIF/WEBP, smoke test exe prošel. Testy `tests/test_office_frames.py`. Celá sada 271 testů OK, snímek detekce shodný.
4. **Samostatné TIFF, GIF a WEBP** v `formats.IMAGES` a `identify` podle obsahu. `main` už TIFF jako sken umí, takže jde jen o sjednocení.
5. **Sledování složek** (`anonymizer/watch.py`, `tests/test_watch.py`) a jeho napojení v `gui.py`.
6. **Pravidla v `rules.py` a `czech.py`**: `find(generic=False)`, učení příjmení a organizací napříč dávkou (`remember_literal`, `learned`, `brands`), nové druhy SPZ, VIN, WEB, DS a UCET2, slovenské IBAN a DIČ, předvolba +421. Tady se obě detekce jmen nejvíc kříží. Nejdřív ověř, co z toho `main` už pokrývá (rodiny příjmení, slovník jmen), a přenes jen rozdíl.

**Srovnání bodu 6 (2026-11-30, jen čtení, 17 syntetických vět, každá jednou):**

| Případ | `main` | stará větev |
|---|---|---|
| SPZ, VIN, WEB, ID DS | nenalezeno | nalezeno |
| Číslo účtu bez štítku (`123456789/0100`) | nenalezeno | nalezeno |
| Slovenský IBAN `SK…` | jen jako účet, ne celý IBAN | nalezeno jako IBAN |
| Slovenské DIČ `SK…` | nenalezeno | nalezeno |
| IČO za „identifikační číslo osoby“ | nenalezeno | nalezeno |
| Adresa za „bytem“ (`Kolín`) | nenalezeno | nalezeno |
| Organizace (`ALFA Stavby s.r.o.`) | označena jako osoba | označena jako organizace |
| Učení napříč texty (příjmení `Novákovi`, firma) | nic | nalezeno |
| `find(generic=False)` | neexistuje | existuje |
| RČ s lomítkem i bez, telefon `+421`, účet za štítkem, jméno po „pan“, jméno ze dvou slov, slovenské „Meno:“ | shodně | shodně |

Závěr: `main` nemá nic, co by stará větev neuměla, ale stará větev umí navíc výše uvedené. Přenášet se bude jen tento rozdíl. Nepokryto sondou: ošetření skloňovaných slovenských příjmení a slovník jmen (obojí je na `main` rozsáhlejší), a `DOKLAD` s „preukaz“ (nenalezeno ani jedním).

**Bod 6, první část hotova (2026-11-30):** přenesena nová pravidla SPZ, VIN, ID DS, účet bez štítku (`UCET2`), slovenské IBAN a DIČ, IČO za „identifikační číslo osoby“ a doklad bez dvojtečky (`DOKLAD2`). Kódy jsou v `rules.py`, legenda Markdownu v `markdown.py`, testy `tests/test_rule_cases.py` (17 vět z `synthetic_spis.RULE_CASES`) a rozšířený test rychlého skenování. Do syntetického spisu přibyl dokument D18, referenční snímek `tests/snapshots/detection_main.txt` je obnoven. Celá sada OK, úniky 0, zpracování pravidel je o asi třetinu pomalejší (1,06 s místo 0,78 s na MB textu).

**Z bodu 6 zbývá a nebylo přeneseno:**
- **`WEB`** (internetové adresy, zachytí i e-mail s OCR-poškozeným `@`). Na `main` zachytí i technické řetězce (názvy a atributy v Office, domény `example.test`) a výstupní brána pak soubor zadrží; stará větev to řešila `find(generic=False)` ve všech volajících. Potřebuje samostatný krok.
- **Učení napříč texty** (`remember_literal`, naučená příjmení, firmy a značky). Hodí se k bodu 1, kde se `remember_literal` používá.
- **Organizace následovaná textem** (`Žalobce ALFA Stavby s.r.o. podal žalobu`): `main` ji označí jako osobu, `s.r.o.` zůstane a kontrola výstupu pak celý Markdown zadrží (bezpečné, ale nevydá se). Pravidlo `COMPANY` v `czech.py` vyžaduje čárku nebo konec řádku za právní formou. Stará větev má `organisation_findings`.
- **Chyba už na `main`:** štítek za slovenským polem `Meno:` se při kontrole výstupu znovu najde jako údaj (`Meno: [X3]`) a Markdown se zadrží. Obě věty jsou v `synthetic_spis.RULE_GAPS`, takže jsou ve spisu vynechány a testují se jen pravidly.
- **Samostatné město za „bydlí v“** (`Žalovaný bydlí v Kolíně.`): `main` najde adresu jen s ulicí, stará větev i samotné město.

Pořadí dál (podle zadání): zbytek bodu 6 má přednost před 4 a 5, potom 4, 5 a nakonec 1. Body 2 a 3 jsou hotové, první část bodu 6 také.

## Další kroky po přenosu
Původní seznam z větve: ZIP na vstupu i výstupu, HTML, RTF, ODF, EML/MSG, DOC/XLS/PPT, MD/LOG/YAML/INI a čeština. Podle `main` je většina hotová. Před dalším vývojem porovnej `BACKLOG.md` s tím, co už `main` umí.

## Poznámky
- `TOKEN_OPTIMIZATION_REPORT.md` v kořeni je jen lokální poznámka k nastavení Clauda. Nepatří do repozitáře, necommituj ho.
- Nic z tohoto kroku nebylo odesláno na GitHub.
