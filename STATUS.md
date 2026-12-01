# Stav vývoje SpisRedakt

Krátký předávací list pro další session. Čti ho místo celých přepisů.

## Cíl
Offline anonymizátor celého exekučního spisu (ZIP včetně JSON, HTML, XML, Office, PDF, skenů).
Výstup musí být bezpečný pro práci v Claude nebo ChatGPT bez další kontroly člověkem.
Co nejde ověřit, se nevydá.

## Pravidla
- Pouze syntetická data. Reálné dokumenty slouží jen k pochopení rozložení a jejich údaje se nikam nepřenášejí.
- Postup je test-first (RED, pak GREEN).
- Žádné vydání: žádná publikace, merge do main ani tag. Commit a push na `port-branch-features` po každém dokončeném kroku jsou povolené (zadání 2026-11-30).
- Komunikace probíhá česky.
- Commit identita: `vitbicej-ui <vitbicej-ui@users.noreply.github.com>`.
- Malé session: čti jen úseky souborů (Grep, offset a limit), nikdy celé velké soubory ani přepisy.

## Testy
- Spouštěj přes `.venv`: `.venv/Scripts/python -m unittest tests.test_processing -q` (nebo jeden modul či třídu).
- Celou sadu spouštěj jen na konci, s `SPISREDAKT_TEST_TESSDATA=tessdata` a `QT_QPA_PLATFORM=offscreen`.

## Cíl 1.0.0 (zadání 2026-11-30)

Hotová verze 1.0.0, která na češtině splní kritérium na **testovací** části korpusu `eval_cs`.
Slovenština zůstává ve stávajícím stavu (slovak_register, slovenské části forms.py, +421, chyba „Meno:“
v RULE_GAPS, doklad „preukaz“); slovenské testy, které procházejí, musí procházet dál.

**Kritérium (prahy se po změření nemění):**
- ≥ 90 % dokumentů vydáno bez jediného úniku identifikátoru fyzické osoby (zadržený = neúspěch),
- recall JMENO a ADRESA ≥ 97 %; RC, NAROZENI, UCET, IBAN, TELEFON, EMAIL, DOKLAD ≥ 99 %,
- zbytečně skrytý chráněný text ≤ 5 %,
- celá sada testů projde a snímek detekce (`tests/snapshots/detection_main.txt`) se nezhorší.
Když kategorie uvízne pod prahem: zastavit a napsat uživateli proč. Nerozšiřovat začernění naslepo.

**Korpus `eval_cs`** (zmrazený, commit „Freeze Czech evaluation corpus“): generátor `eval_cs/generate.py` napsal
subagent bez čtení pravidel; dev a test po 6 spisech × 16 dokumentech (DOCX 27, PDF 32, sken PDF 12,
TIFF 11, XLSX 8, EML 6), test má jiný seed i formulace. Otisky `eval_cs/corpus.sha256`. Generátor ani
test se už nemění; chybu v korpusu jen nahlásit uživateli.
**Měření:** `SPISREDAKT_TEST_TESSDATA=tessdata .venv/Scripts/python scripts/evaluate_cs.py dev|test`
(asi 2 min na část, spisy paralelně). Měří anonymizované kopie po dokumentech (ne Markdown). `--per-doc`
jen pro dev. Ladicí výpisy hodnot jen na dev a jen ve scratchpadu, nikdy na testu.

**Výchozí stav (2026-11-30, `04b212d` + korpus):**

| | dev | test |
|---|---|---|
| vydáno | 92/96 (95,8 %) | 96/96 (100 %) |
| **vydáno bez úniku** | **9/96 (9,4 %)** | **9/96 (9,4 %)** |
| JMENO | 98,6 % | 98,3 % |
| ADRESA | 45,4 % | 29,1 % |
| RC | 100 % | 100 % |
| NAROZENI | 87,6 % | 94,5 % |
| TELEFON | 100 % | 92,0 % |
| EMAIL | 100 % | 100 % |
| UCET | 100 % | 100 % |
| IBAN | 100 % | 100 % |
| DOKLAD | 100 % | 100 % |
| SPZ | 21,4 % | 91,3 % |
| DIC / DS / VIN (FO) | 100 % | 100 % |
| firmy: FIRMA / IČO / sídlo | 83,8 / 80,8 / 76,9 % | 82,7 / 90,0 / 47,1 % |
| zbytečně skrytý chráněný text | 10,0 % | 6,6 % |

Dev: 4 DOCX zadrženy (`office_name_attribute_sensitive`). Na dev převažují úniky adres (ulice s předložkou
„K Lesu“, PSČ s obcí, část obce „Beroun-Město“, samotné město za „bydlí v“) a skrytí „Praha 5“
v „Exekutorský úřad Praha 5“. Neověřitelné výskyty (OCR je ve vstupu nepřečte): dev 161, test 138.

**Plán kroku 2 (každá položka zvlášť, test RED→GREEN, celá sada, snímek, evaluate dev, README, STATUS):**
1. [x] WEB s find(generic=False) ve všech volajících (2026-12-01): nový druh `WEB` (`[Wn]`), `Rules.find(..., generic=False)` přeskočí WEB v atributech Office a ODF, názvech XML a hlavičkách e-mailu. Ponechány weby veřejné správy (`PUBLIC_DOMAINS`), domény velkým písmenem (značka) a `.test` – tak to vyžadují existující testy `OcrAtSignTests` a `EmailLookalikeTests`. Celá sada OK, snímek: jen nález WEB v D18 a legenda (reference obnovena). Dev beze změny (korpus WEB neobsahuje).
2. [x] firma následovaná textem (2026-12-01): `czech.company_in_sentence` (slova s velkým písmenem před právní formou, bez rolí). Věta je vyřazena z `RULE_GAPS`, snímek obnoven. Dev: PO:FIRMA 83,8 → 87,5 %, skrytý chráněný text 10,0 → 10,3 %.
3. [x] samotné město za „bydlí v“ / „bytem“ (2026-12-01): `czech.TOWN`. Kontrola Markdownu (`batch.release_values`) nepředává detektoru úniků adresu bez čísla domu (detektor by vyhodil ValueError a Markdown zadržel). Dev: ADRESA 45,4 → 51,6 %, bez úniku 9,4 → 12,5 %.
4. [x] učení napříč dávkou (2026-12-01): příjmení `main` už uměl; přeneseny firmy a značky (`Rules.learn_company`, `brand_candidates`, `FOLD`), ořez rolí a malých slov před názvem (`czech.trim_company`), čárka před právní formou v `COMPANY`. `remember_literal` nepřeneseno (slouží slovenským/formulářovým polím z bodu 1). Test stability: 2193 → 2268 náhrad (naučená firma 75×). Dev: FIRMA 87,5 → 100 %, JMENO 98,6 → 99,8 %, skrytý chráněný text 10,4 %.
5. [x] samostatné TIFF, GIF, WEBP na vstupu (2026-12-01): GIF a WEBP jsou v `formats.SCANS`, `identify` je pozná podle signatury, `formats.open_scan` převede snímky přes Pillow na stránky (MuPDF WEBP neumí) a dál jdou cestou skenu TIFF (výstup PDF, Markdown přes `extract._tiff`). Test `tests/test_image_scans.py`. Snímek i dev beze změny.
6. z bodu 1 níže:
   - [x] obecná kontrola výstupu (2026-12-01): `documents.recheck` (OCR hotového obrazu, 2 kola dočernění, pak `pdf_residual_data`), test `tests/test_recheck.py`. Dev: JMENO 100 %, SPZ 42,9 %, bez úniku 13,5 %, skrytý chráněný text 11,4 %.
   - [x] český výpis z rejstříku trestů (2026-12-01, port udělal subagent): nový `anonymizer/forms.py` (jen české popisky, tolerance jedné chyby OCR), `documents.form_areas` (stránka s nadpisem výpisu nebo ≥ 6 popisky → černí se pruhy hodnot; nadpis bez popisků → `form_fields_missing`), `recheck(form=True)` → `form_field_unredacted`, Markdown výpis vynechá (`withheld_cz_register`). Slovenská cesta beze změny a běží dřív. Nepřeneseno: `graphic_blocks`, `form_needs_ocr`, rozšířené pruhy, `remember_literal`. Test `tests/test_cz_register.py`. Celá sada 288 OK, snímek beze změny, dev beze změny.
7. [~] iterace podle dev (zastaveno, viz „Výsledek iterace a ZASTAVENÍ“), od kategorie s nejnižším recallem
   - [x] SPZ (2026-12-01): holá značka `SPZ2`, sloupce `RZ`/`SPZ`/`Registrační značka`, nadpis s lomítkem (`Nar. / IČO`). Dev: SPZ 42,9 → 100 %, NAROZENI 87,6 → 100 %, bez úniku 21,9 %.
   - [x] ADRESA (2026-12-01): `czech.POSTAL`, `CITY_FULL`, `LINE_STREET`, `ADDRESS_TAIL`, `EXTRA_ADDRESS` (blok s PSČ, samotné PSČ s obcí, `č. p.`, katastrální území/obec), ulice s předložkou K/U/V/S/Z/O. Test stability: hashe obnoveny (zlepšení). Dev: ADRESA 51,6 → 93,8 %, PO:ADRESA a PO:ICO 100 %, bez úniku 21,9 → 81,2 %, skrytý chráněný text 11,7 %.
   - [x] Oprava měření (2026-12-01, `078b4ac`, `47ce030`): u PDF/skenů vydaných jako obraz se každý výskyt najde ve vstupu (textová vrstva, u skenů OCR vstupu) a jako skrytý se počítá, když jsou ve výstupu sloupce pixelů jeho rámečku plně černé (≥ 90 % výšky). Dřívější porovnání OCR vstupu a výstupu chybovalo kvůli šumu OCR u začernění. Výchozí stav je nutné přeměřit touto metodou (worktree na `04b212d` + aktuální `scripts/evaluate_cs.py`).
   - [x] Písma v Office (2026-12-01): atributy prvků písma (`office.FONT_ELEMENTS`) se nekontrolují; 4 DOCX ve spis03 se zadržovaly kvůli „Times New Roman“ (osoba Roman). Benchmark měl degenerovaná syntetická čísla (100000000), která detektor našel v `fontTable.xml`; data opravena. Dev: vydáno 96/96, bez úniku 83/96 (86,5 %), ADRESA 95,1 %, skrytý text 3,9 %.
   - [x] Naučené části adres (2026-12-01): `Rules.learn_address` (části před PSČ, ne obec za PSČ, ne jednoslovná obec, bez PSČ jen ulice s číslem a ne `Praha 5`), `czech.OFFICE_BEFORE` ořízne obec úřadu z FREE_ADDRESS. **Dev: vydáno 96/96, bez úniku 92/96 (95,8 %), ADRESA 98,6 %, ostatní druhy 100 %, skrytý chráněný text 2,3 %.**
   - Stav dev po `47ce030`: vydáno 92/96, **bez úniku 81/96 (84,4 %)**, ADRESA 95,6 % (12 úniků), PO:ICO 98,1 %, ostatní druhy 100 %, skrytý chráněný text 4,2 %. Zbývá: víceodstavcové adresní bloky v DOCX (ulice a část obce v samostatných odstavcích), OCR šum ve skenech.
Sledování složek odloženo do BACKLOG.md.

## Výsledek iterace a ZASTAVENÍ (2026-12-01, `492a94f` + nadpisy sloupců)

Měřeno opravenou metodou (`47ce030`; výchozí stav přeměřen stejnou metodou na `04b212d`).

| druh / ukazatel | dev výchozí | dev nyní | **test výchozí** | **test nyní** | práh |
|---|---|---|---|---|---|
| vydáno | 92/96 | 96/96 | 96/96 | 96/96 | – |
| **vydáno bez úniku** | 7,3 % | **95,8 %** | 5,2 % | **54,2 %** | ≥ 90 % |
| JMENO | 98,8 % | 100 % | 98,5 % | 98,5 % | ≥ 97 % |
| ADRESA | 40,4 % | 98,6 % | 21,6 % | **89,2 %** | ≥ 97 % |
| RC | 100 % | 100 % | 100 % | 100 % | ≥ 99 % |
| NAROZENI | 87,5 % | 100 % | 93,3 % | **93,3 %** | ≥ 99 % |
| TELEFON | 100 % | 100 % | 91,8 % | **91,8 %** | ≥ 99 % |
| EMAIL / UCET / IBAN / DOKLAD | 100 % | 100 % | 100 % | 100 % | ≥ 99 % |
| SPZ | 43,8 % | 100 % | 80,0 % | 100 % | – |
| firmy: FIRMA / IČO / sídlo | 70 / 79 / 71 % | 100 / 100 / 100 % | 79 / 90 / 44 % | 100 / 90 / 94 % | – |
| zbytečně skrytý chráněný text | 4,0 % | 2,3 % | 3,7 % | **5,3 %** | ≤ 5 % |

Test podle formátu (dokumentů / bez úniku): DOCX 27/14, PDF 32/19, sken PDF 12/11, TIFF 11/8, **XLSX 8/0, EML 6/0**.
Test, úniky podle formátu a druhu (jen počty): EML TELEFON 9; DOCX ADRESA 11, JMENO 5, NAROZENI 1; PDF ADRESA 10, JMENO 3;
XLSX ADRESA 6, NAROZENI 2; TIFF ADRESA 1, JMENO 1, NAROZENI 1; sken PDF ADRESA 1.

**Proč zastaveno:** dev je nasycený (95,8 % bez úniku, všechny druhy nad prahem), ale na testu zůstávají pod prahem
ADRESA, NAROZENI, TELEFON a skrytý text. Test má záměrně jiné formulace a šablony, takže dev už nedává signál, co opravit.
Další pokrok by vyžadoval buď pohled na jednotlivé chyby testu (zakázáno), nebo plošné začerňování (zakázáno).
Obecné sondy z vlastních syntetických vět (telefony, data narození, adresy, e-maily s citací, přílohy TXT/PDF, HTML část)
žádnou další mezeru nenašly. NAROZENI, TELEFON a JMENO mají na testu přesně stejné počty úniků jako ve výchozím stavu
a všechny úniky telefonu jsou v EML (6 ze 6 e-mailů), což může ukazovat i na systematickou vlastnost (nebo chybu) korpusu
nebo měření u EML a XLSX – neověřeno, protože by to znamenalo prohlížet jednotlivé testovací dokumenty.

**Co by pomohlo (rozhodnutí uživatele):** (a) druhá nezávislá dev sada s dalšími formulacemi od nového subagenta (generátor
ani test se nemění), (b) povolit kontrolu, zda úniky EML/XLSX na testu nejsou chybou korpusu či měření (bez ladění pravidel
podle nich), (c) jiný postup podle uživatele.

VERSION zůstává 0.9.0: kritérium 1.0.0 není splněno.

**Neřešené:** viz výše; dále sledování složek (BACKLOG), `graphic_blocks`/`form_needs_ocr` ze staré větve, slovenština (dle zadání).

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
- Větev `port-branch-features` je na GitHubu (`origin`); push po každém dokončeném kroku je povolený, do `main` se nemerguje, netaguje ani nevydává.
