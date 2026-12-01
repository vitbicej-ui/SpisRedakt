# Hodnoticí korpus českých exekučních spisů (eval_cs)

Syntetický korpus pro měření kvality anonymizace SpisRedaktu. Všechny osoby, firmy, adresy,
rodná čísla, účty a další údaje jsou vymyšlené (rodná čísla, IČO a čísla účtů mají jen správný
formát a kontrolní součet). Korpus vznikl nezávisle na pravidlech anonymizéru – generátor
nečte kód v `anonymizer/` ani testy.

## Obsah

Každý split (`dev`, `test`) má 6 vymyšlených exekučních spisů (`spis01`–`spis06`) po 16 dokumentech:
žaloba, plná moc, platební rozkaz, výpis z OR, pověření / usnesení o nařízení exekuce, vyrozumění
o zahájení, výzva ke splnění, lustrace banky, ČSSZ a registru vozidel, výpis z KN (LV), exekuční
příkaz (účet / mzda / movité věci), dražební vyhláška, příkaz k úhradě nákladů, e-mailová
korespondence a rozpis pohledávky.

Formáty: DOCX, PDF s textovou vrstvou, sken jako PDF jen s obrázkem (JPEG, 200 dpi, šedotón),
sken jako TIFF (LZW 200 dpi šedotón nebo Group4 300 dpi), XLSX (sharedStrings i inlineStr)
a EML (hlavičky podle RFC 2047, přílohy TXT a PDF). Skeny jsou mírně natočené (max. 0,45°)
a mají řídký šum.

`test` má jiný seed, jiné formulace a šablony dokumentů a většinou jiné osoby, firmy a ulice.

## Generování

```bash
.venv/Scripts/python eval_cs/generate.py --split dev --out eval_cs/corpus/dev
.venv/Scripts/python eval_cs/generate.py --split test --out eval_cs/corpus/test
```

Generátor je deterministický (dev seed 20261130, test seed 777013, pevná metadata a časy
v PDF, DOCX, XLSX, ZIP a EML), takže stejný split dává soubory shodné bajt po bajtu. Používá jen
stdlib, python-docx, PyMuPDF, Pillow a lxml, bez sítě. Písma jsou vestavěná písma PyMuPDF.

Na konci každého dokumentu generátor ověří, že každý `text`, každá část z `parts` a každý chráněný
řetězec se v textu dokumentu skutečně vyskytuje (chráněné řetězce přesně tolikrát, kolikrát jsou
v manifestu). Kontroluje také text vytažený z hotového DOCX, PDF, XLSX a EML (u skenů z PDF před
rastrováním).

## Manifest

`corpus/<split>/manifest.json` (UTF-8):

```json
{"split": "dev", "seed": 20261130, "documents": [
  {"file": "spis01/07_vyzva.docx", "case": "spis01", "type": "vyzva_ke_splneni", "format": "docx",
   "sensitive": [{"kind": "JMENO", "text": "…", "parts": ["…"], "person": true}],
   "protected": ["Okresní soud v …", "§ 46 odst. 6 zákona č. 120/2001 Sb."]}]}
```

- `format`: `docx`, `pdf`, `scan_pdf`, `tiff`, `xlsx`, `eml`.
- `sensitive`: jedna položka za každý výskyt. `kind` je JMENO, ADRESA, RC, NAROZENI, TELEFON, EMAIL,
  UCET, IBAN, ICO, DIC, DOKLAD, SPZ, VIN, DS nebo FIRMA. `text` je přesně tvar z dokumentu,
  u víceřádkové adresy spojený mezerou. `parts` jsou podřetězce, které musí po anonymizaci zmizet:
  u jmen tvary příjmení (bez titulů a křestního jména), u adres ulice s číslem, PSČ s obcí a část
  obce, u firem název bez právní formy, u čísel celý údaj. `person` je `true` u fyzických osob
  (včetně úředních osob a advokátů), `false` u firem.
- `protected`: každý výskyt textu, který se skrýt nesmí (soudy, úřady, citace zákonů, judikatura,
  částky, data rozhodnutí, běžná slova shodná s příjmeními psaná malými písmeny).
- Vlastní spisové značky spisu (např. `… EX …/24`, `… C …/2023`) nejsou v manifestu vůbec.
- Banky a jiné instituce bez osobních údajů nejsou označené ani jako citlivé, ani jako chráněné.

Poznámky pro hodnocení:

- Obce v názvech soudů a úřadů jsou schválně stejné jako v adresách osob. Část adresy (např. tvar
  obce v 6. pádě) se proto může objevit i uvnitř chráněného názvu soudu. Hodnotit je tedy potřeba
  podle výskytů, ne hledáním podřetězce v celém dokumentu.
- U EML jsou jména a e-maily v hlavičkách From/To/Cc/Subject v manifestu v dekódované podobě,
  v souboru jsou zakódovaná podle RFC 2047. Text příloh patří k dokumentu e-mailu.
- Skeny (`scan_pdf`, `tiff`) nemají textovou vrstvu. Manifest popisuje text, který je na obrázku
  vykreslený.

## Zmrazení

Korpus je zmrazený: soubory v `corpus/` se ručně nemění a negenerují se znovu s jinou verzí
generátoru. Pokud se generátor změní, vznikne nová verze korpusu v nové složce a výsledky
na staré a nové verzi se nesmí srovnávat. Split `test` slouží jen ke konečnému měření, ladí se
na `dev`.

## Zmrazení

Korpus je zmrazený od 30. 11. 2026: generátor ani soubory testovací části se nemění. Otisky všech
souborů jsou v `eval_cs/corpus.sha256` (`cd eval_cs/corpus && sha256sum -c ../corpus.sha256`).
Chyba nalezená v korpusu se jen nahlásí, neopravuje se.

Měření: `python scripts/evaluate_cs.py dev|test` (s `SPISREDAKT_TEST_TESSDATA`). Na testovací části se
dívá jen na souhrnná čísla, podle jednotlivých chyb se ladí jen na `dev`.

Písma vložená do PDF (jako podmnožina) jsou vestavěná písma PyMuPDF: Nimbus Sans (URW, AGPL)
a Charis SIL (SIL OFL).
