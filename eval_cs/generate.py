#!/usr/bin/env python3
"""Synthetic Czech enforcement-file evaluation corpus generator (SpisRedakt).

All people, companies, numbers and addresses are invented. The generator is
deterministic: the same split always yields byte-identical files.

Usage: python eval_cs/generate.py --split dev|test --out eval_cs/corpus/<split>
"""
import argparse
import email.policy
import email.utils
import html
import io
import json
import os
import random
import re
import sys
import unicodedata
import zipfile
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from email import message_from_bytes
from email.headerregistry import Address as MailAddress
from email.message import EmailMessage

import docx
import fitz
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt
from PIL import Image

SEEDS = {"dev": 20261130, "test": 777013}
ZIP_DT = (2024, 1, 1, 0, 0, 0)
FIXED_DT = datetime(2024, 1, 1, tzinfo=timezone.utc)

# --------------------------------------------------------------------------- names

M_FIRST = {}
for _l in """
Jan Jana Janu Jana Jane Janu Janem
Petr Petra Petru Petra Petře Petru Petrem
Martin Martina Martinu Martina Martine Martinu Martinem
Pavel Pavla Pavlu Pavla Pavle Pavlu Pavlem
Tomáš Tomáše Tomáši Tomáše Tomáši Tomáši Tomášem
Jiří Jiřího Jiřímu Jiřího Jiří Jiřím Jiřím
Lukáš Lukáše Lukáši Lukáše Lukáši Lukáši Lukášem
Jakub Jakuba Jakubu Jakuba Jakube Jakubu Jakubem
Ondřej Ondřeje Ondřeji Ondřeje Ondřeji Ondřeji Ondřejem
Michal Michala Michalu Michala Michale Michalu Michalem
Václav Václava Václavu Václava Václave Václavu Václavem
Karel Karla Karlu Karla Karle Karlu Karlem
Josef Josefa Josefu Josefa Josefe Josefu Josefem
Zdeněk Zdeňka Zdeňku Zdeňka Zdeňku Zdeňku Zdeňkem
Radek Radka Radku Radka Radku Radku Radkem
Marek Marka Marku Marka Marku Marku Markem
Miroslav Miroslava Miroslavu Miroslava Miroslave Miroslavu Miroslavem
Roman Romana Romanu Romana Romane Romanu Romanem
Vojtěch Vojtěcha Vojtěchu Vojtěcha Vojtěchu Vojtěchu Vojtěchem
Filip Filipa Filipu Filipa Filipe Filipu Filipem
Aleš Aleše Aleši Aleše Aleši Aleši Alešem
Daniel Daniela Danielu Daniela Danieli Danielu Danielem
Stanislav Stanislava Stanislavu Stanislava Stanislave Stanislavu Stanislavem
Libor Libora Liboru Libora Libore Liboru Liborem
Petro Petra Petrovi Petra Petro Petrovi Petrem
Andrij Andrije Andrijovi Andrije Andriji Andrijovi Andrijem
Klaus Klause Klausovi Klause Klausi Klausovi Klausem
Thomas Thomase Thomasovi Thomase Thomasi Thomasovi Thomasem
""".strip().splitlines():
    _f = _l.split()
    M_FIRST[_f[0]] = _f

M_POOL = ["Jan", "Petr", "Martin", "Pavel", "Tomáš", "Jiří", "Lukáš", "Jakub", "Ondřej", "Michal", "Václav",
          "Karel", "Josef", "Zdeněk", "Radek", "Marek", "Miroslav", "Roman", "Vojtěch", "Filip", "Aleš",
          "Daniel", "Stanislav", "Libor"]
F_POOL = ["Jana", "Petra", "Lucie", "Kateřina", "Eva", "Marie", "Hana", "Lenka", "Veronika", "Tereza", "Alena",
          "Zuzana", "Monika", "Martina", "Ivana", "Markéta", "Jitka", "Michaela", "Barbora", "Simona", "Dana",
          "Renata", "Šárka", "Jaroslava"]


def fem_first(n):
    if n.endswith("ie"):
        return [n, n, n[:-1] + "i", n[:-1] + "i", n, n[:-1] + "i", n[:-1] + "í"]
    if not n.endswith("a"):
        return [n] * 7
    st = n[:-1]
    last = st[-1]
    soft = {"k": st[:-1] + "ce", "h": st[:-1] + "ze", "g": st[:-1] + "ze", "r": st[:-1] + "ře"}
    dl = soft.get(last) or (st + "ě" if last in "dtnbpvfm" else st + "e")
    return [n, st + "y", dl, st + "u", st + "o", dl, st + "ou"]


def male_sur(s):
    mov = s.endswith("*")
    s = s.rstrip("*")
    if s.endswith("ý"):
        st = s[:-1]
        return [s, st + "ého", st + "ému", st + "ého", s, st + "ém", st + "ým"]
    if s.endswith("í"):
        return [s, s + "ho", s + "mu", s + "ho", s, s + "m", s + "m"]
    if s.endswith("a"):
        st = s[:-1]
        return [s, st + "y", st + "ovi", st + "u", st + "o", st + "ovi", st + "ou"]
    st = s[:-2] + s[-1] if mov else s
    if st[-1] in "šžčřcjťďňsz":
        return [s, st + "e", st + "ovi", st + "e", st + "i", st + "ovi", st + "em"]
    if st.endswith(("k", "h", "g", "ch")):
        voc = st + "u"
    elif st.endswith("r") and st[-2] not in "aeiouyáéíóúůýě":
        voc = st[:-1] + "ře"
    else:
        voc = st + "e"
    return [s, st + "a", st + "ovi", st + "a", voc, st + "ovi", st + "em"]


def female_sur(s):
    mov = s.endswith("*")
    s = s.rstrip("*")
    if s.endswith("í"):
        return [s] * 7
    if s.endswith("ý"):
        x = s[:-1] + "á"
    elif s.endswith("a"):
        x = s[:-1] + "ová"
    elif mov:
        x = s[:-2] + s[-1] + "ová"
    else:
        x = s + "ová"
    b = x[:-1]
    return [x, b + "é", b + "é", b + "ou", x, b + "é", b + "ou"]


COMMON_SUR = ["Novák", "Kovář", "Liška", "Černý", "Malý", "Veselý"]
SUR_POOL = {
    "dev": ["Svoboda", "Dvořák", "Procházka", "Kučera", "Hájek*", "Pokorný", "Beneš", "Fiala", "Doležal", "Zeman",
            "Krejčí", "Růžička", "Král", "Šimek*", "Holub", "Kopecký", "Marek*", "Havlík", "Sedláček*", "Machala"],
    "test": ["Horák", "Pospíšil", "Hrubý", "Jelínek*", "Kratochvíl", "Vávra", "Urban", "Bartoš", "Štěpánek*",
             "Vlček*", "Sýkora", "Navrátil", "Polák", "Kříž", "Blažek*", "Matoušek*", "Říha", "Tichý", "Bureš",
             "Kolář"],
}
STREETS = {
    "dev": ["Husova", "Palackého", "Masarykova", "Jungmannova", "Komenského", "Smetanova", "Nádražní", "Zahradní",
            "Polní", "Lipová", "Školní", "Sokolská", "Havlíčkova", "Na Výsluní", "U Rybníka", "K Lesu"],
    "test": ["Tylova", "Pražská", "Družstevní", "Lesní", "Žižkova", "Mánesova", "Čechova", "Riegrova",
             "Revoluční", "Okružní", "Luční", "Vrchlického", "V Zahradách", "Za Mostem", "Na Stráni", "U Školy"],
}
FIRMS = {
    "dev": ["ALFA Stavby", "Beta Logistik", "KOVO Hradil", "Zelená zahrada", "Credit Plus Finance",
            "Pekárna U Mlýna", "Delta Energie", "Rychlé půjčky CZ", "STAVEBNINY Horizont", "Autoservis Sever",
            "Trans Morava", "Lékárna Na Rohu"],
    "test": ["OMEGA Reality", "Gama Finance", "TECHNO-METAL", "Modrý kámen", "Severní teplárna", "Kapitál Invest",
             "Hostinec Na Hrázi", "ELEKTRO Vltava", "Truhlářství Dub", "Zdravá výživa", "Logistika Střed",
             "Fénix Leasing"],
}
LEGAL = [(" ", "s.r.o."), (", ", "s.r.o."), (" ", "a.s."), (", ", "a.s."), (" ", "spol. s r.o.")]
FOREIGN = {  # (gender, first, surname, order, surname declines)
    "dev": {"vn_m": ("m", "Van Hung", "Nguyen", "sf", False), "vn_f": ("f", "Thi Lan", "Tran", "sf", False),
            "ua": ("m", "Petro", "Melnyk", "fs", True), "de": ("m", "Klaus", "Schneider", "fs", True)},
    "test": {"vn_m": ("m", "Van Duc", "Pham", "sf", False), "vn_f": ("f", "Thi Mai", "Hoang", "sf", False),
             "ua": ("f", "Oksana", "Kovalenko", "fs", False), "de": ("f", "Sabine", "Wagner", "fs", False)},
}

# city, locative, PSC, city parts, dash style (Praha 4 – Nusle), district city, region
CITIES = [
    ("Kolín", "Kolíně", "280 02", ["Kolín II", "Kolín III"], False, "Kolín", "stc"),
    ("Nymburk", "Nymburce", "288 02", [], False, "Nymburk", "stc"),
    ("Kutná Hora", "Kutné Hoře", "284 01", ["Hlouška"], False, "Kutná Hora", "stc"),
    ("Benešov", "Benešově", "256 01", [], False, "Benešov", "stc"),
    ("Beroun", "Berouně", "266 01", ["Beroun-Město"], False, "Beroun", "stc"),
    ("Kladno", "Kladně", "272 01", ["Kročehlavy"], False, "Kladno", "stc"),
    ("Mladá Boleslav", "Mladé Boleslavi", "293 01", ["Mladá Boleslav II"], False, "Mladá Boleslav", "stc"),
    ("Pardubice", "Pardubicích", "530 02", ["Zelené Předměstí"], False, "Pardubice", "par"),
    ("Chrudim", "Chrudimi", "537 01", [], False, "Chrudim", "par"),
    ("Hradec Králové", "Hradci Králové", "500 02", ["Pražské Předměstí"], False, "Hradec Králové", "hk"),
    ("Jihlava", "Jihlavě", "586 01", [], False, "Jihlava", "vys"),
    ("Tábor", "Táboře", "390 02", [], False, "Tábor", "jc"),
    ("Praha 4", "Praze", "140 00", ["Nusle", "Michle", "Krč"], True, "Praha 4", "pha"),
    ("Praha 5", "Praze", "150 00", ["Smíchov", "Košíře"], True, "Praha 5", "pha"),
    ("Brno", "Brně", "616 00", ["Žabovřesky"], True, "Brno", "jm"),
]
CITY = {c[0]: c for c in CITIES}
VILLAGES = [("Bečváry", "Bečvárech", "281 43", "Kolín"), ("Lhota", "Lhotě", "273 01", "Kladno"),
            ("Krchleby", "Krchlebech", "288 02", "Nymburk"), ("Vrdy", "Vrdech", "285 71", "Kutná Hora"),
            ("Tuněchody", "Tuněchodech", "537 01", "Chrudim")]
REGION = {  # appellate court, cadastral office
    "stc": ("Krajský soud v Praze", "Katastrální úřad pro Středočeský kraj"),
    "par": ("Krajský soud v Hradci Králové", "Katastrální úřad pro Pardubický kraj"),
    "hk": ("Krajský soud v Hradci Králové", "Katastrální úřad pro Královéhradecký kraj"),
    "vys": ("Krajský soud v Brně", "Katastrální úřad pro Vysočinu"),
    "jc": ("Krajský soud v Českých Budějovicích", "Katastrální úřad pro Jihočeský kraj"),
    "pha": ("Městský soud v Praze", "Katastrální úřad pro hlavní město Prahu"),
    "jm": ("Krajský soud v Brně", "Katastrální úřad pro Jihomoravský kraj"),
}
EU_CITIES = {"dev": ["Praha 5", "Kolín", "Pardubice", "Jihlava", "Kladno", "Tábor"],
             "test": ["Praha 4", "Hradec Králové", "Nymburk", "Beroun", "Chrudim", "Brno"]}
BANKS = [("0100", "Komerční banka, a.s."), ("0300", "Československá obchodní banka, a. s."),
         ("0800", "Česká spořitelna, a.s."), ("2010", "Fio banka, a.s."), ("3030", "Air Bank a.s."),
         ("5500", "Raiffeisenbank a.s."), ("0600", "MONETA Money Bank, a.s.")]
CARS = [("ŠKODA", "Octavia"), ("ŠKODA", "Fabia"), ("VOLKSWAGEN", "Golf"), ("FORD", "Focus"),
        ("HYUNDAI", "i30"), ("DACIA", "Duster"), ("PEUGEOT", "308"), ("RENAULT", "Clio")]
WMI = ["TMB", "WVW", "WF0", "TMA", "UU1", "VF3", "VF1"]
MONTHS = ["ledna", "února", "března", "dubna", "května", "června", "července", "srpna", "září", "října",
          "listopadu", "prosince"]
MAIL_DOMAINS = ["posta.example.com", "mail.example.net", "schranka.example.org"]


def fold(s):
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()


def fmt_date(d, f=0):
    if f == 1:
        return "%02d.%02d.%d" % (d.day, d.month, d.year)
    if f == 2:
        return "%d. %s %d" % (d.day, MONTHS[d.month - 1], d.year)
    return "%d. %d. %d" % (d.day, d.month, d.year)


def fmt_money(h):  # h in hellers
    kc, hal = divmod(abs(h), 100)
    s = "{:,}".format(kc).replace(",", " ")
    return ("-" if h < 0 else "") + "%s,%02d Kč" % (s, hal)


# --------------------------------------------------------------------------- model

class Mark:
    def __init__(self, kind, text, parts=None, person=None):
        self.kind, self.text, self.parts, self.person = kind, text, parts, person


class Tpl(str):
    pass


class Num:
    def __init__(self, v):
        self.v = v

    def __str__(self):
        return fmt_money(round(self.v * 100))[:-3]


class Address:
    def __init__(self, street, num, psc, city, cpart=None, dash=False, loc=None, village=False):
        self.street, self.num, self.psc, self.city = street, num, psc, city
        self.cpart, self.dash, self.loc, self.village = cpart, dash, loc, village

    def lines(self):
        first = "%s %s" % (self.street, self.num)
        last = "%s %s" % (self.psc, self.city)
        if self.cpart and self.dash:
            return [first, last + " – " + self.cpart], [first, last, self.cpart]
        if self.cpart:
            return [first, self.cpart, last], [first, self.cpart, last]
        return [first, last], [first, last]

    def render(self, form):
        if form == "loc":
            return self.loc, [self.loc]
        if form == "city":
            t = self.cpart if (self.cpart and self.dash) else self.city
            return t, [t]
        if form == "lv":
            t = "%s, č. p. %s" % (self.cpart or self.city, self.num.split("/")[0])
            return t, [t]
        lines, parts = self.lines()
        return ("\n" if form == "ml" else ", ").join(lines), parts


class Person:
    firm = False

    def __init__(self, gender, first, surs, hyphen=False, order="fs", pre="", post=""):
        self.gender, self.first, self.surs, self.hyphen = gender, first, surs, hyphen
        self.order, self.pre, self.post = order, pre, post
        self.foreign = False

    def name(self, c, st="f"):
        i = c - 1
        fi = self.first[i]
        ss = [x[i] for x in self.surs]
        sur = ("-" if self.hyphen else " ").join(ss)
        up = [x.upper() for x in ss]
        if self.order == "sf":
            base = "%s %s" % (sur, fi)
            t = {"c": "%s %s" % (sur.upper(), fi), "C": base.upper(), "s": sur, "ts": sur}.get(st, base)
            return t, (up if st in ("c", "C") else ss)
        ini = self.first[0][0] + "."
        full = "%s %s" % (fi, sur)
        tit = (self.pre + " " if self.pre else "") + full + (", " + self.post if self.post else "")
        t = {"f": full, "t": tit, "i": "%s %s" % (ini, sur), "r": "%s %s" % (sur, ini),
             "c": "%s %s" % (sur.upper(), fi), "C": full.upper(), "s": sur,
             "ts": (self.pre + " " if self.pre else "") + sur, "sf": "%s %s" % (sur, fi)}[st]
        return t, (up if st in ("c", "C") else ss)


class Firm:
    firm = True
    gender = "f"

    def __init__(self, name, sep, form):
        self.nm, self.sep, self.form = name, sep, form

    def text(self, caps=False):
        n = self.nm.upper() if caps else self.nm
        return n + self.sep + self.form, [n]


class Car:
    pass


# --------------------------------------------------------------------------- invented identifiers

def gen_rc(rng, birth, gender):
    while True:
        serial = rng.randint(0, 999)
        head = "%02d%02d%02d" % (birth.year % 100, birth.month + (50 if gender == "f" else 0), birth.day)
        r = int(head + "%03d" % serial) % 11
        if r != 10:  # remainder 10 would need the legacy exception, skip it
            return "%s/%03d%d" % (head, serial, r)


def gen_ico(rng):
    while True:
        d = [rng.randint(0, 9) for _ in range(7)]
        if d[0] == 0:
            continue
        s = sum(x * w for x, w in zip(d, range(8, 1, -1))) % 11
        c = 1 if s == 0 else 0 if s == 1 else 11 - s
        if c < 10:
            return "".join(map(str, d)) + str(c)


def _mod11(rng, lengths, weights):
    """Digits whose weighted sum (weights aligned from the right) is divisible by 11."""
    while True:
        n = rng.choice(lengths)
        d = [rng.randint(1, 9)] + [rng.randint(0, 9) for _ in range(n - 2)]
        w = weights[-n:]
        last = (-sum(x * y for x, y in zip(d, w[:-1]))) % 11
        if last < 10:
            return "".join(map(str, d + [last]))


def gen_account(rng, bank):
    base = _mod11(rng, [9, 10], [6, 3, 7, 9, 10, 5, 8, 4, 2, 1])
    prefix = _mod11(rng, [2, 6], [10, 5, 8, 4, 2, 1]) if rng.random() < 0.35 else ""
    return (prefix, base, bank)


def fmt_account(a):
    p, b, bank = a
    return (p + "-" if p else "") + b + "/" + bank


def fmt_iban(a, spaced=True):
    p, b, bank = a
    bban = bank + p.zfill(6) + b.zfill(10)
    s = "CZ%02d%s" % (98 - int(bban + "123500") % 97, bban)
    return " ".join(s[i:i + 4] for i in range(0, 24, 4)) if spaced else s


def gen_phone(rng):
    pre = rng.choice(["602", "603", "604", "605", "606", "607", "608", "720", "721", "724", "728", "731", "736",
                      "739", "773", "775", "777", "778"])
    return pre + "".join(str(rng.randint(0, 9)) for _ in range(6))


def fmt_phone(n, f):
    if f == 0:
        return "+420 %s %s %s" % (n[:3], n[3:6], n[6:])
    if f == 1:
        return n
    if f == 2:
        return "%s %s %s %s" % (n[:3], n[3:5], n[5:7], n[7:])
    return "%s %s %s" % (n[:3], n[3:6], n[6:])


def gen_ds(rng):
    return "".join(rng.choice("abcdefghijkmnpqrstuvwxyz23456789") for _ in range(7))


def gen_spz(rng):
    return "%d%s%s %04d" % (rng.randint(1, 9), rng.choice("ABCEHJKLMPSTUZ"),
                            rng.choice("ABCEHJKLMPSTUZ0123456789"), rng.randint(1000, 9999))


def gen_vin(rng):
    al = "ABCDEFGHJKLMNPRSTUVWXYZ0123456789"
    return rng.choice(WMI) + "".join(rng.choice(al) for _ in range(8)) + "%06d" % rng.randint(0, 999999)


def add_months(d, k, rng):
    m = d.month - 1 + k
    return date(d.year + m // 12, m % 12 + 1, rng.randint(10, 28))  # day >= 10 avoids date substrings


# --------------------------------------------------------------------------- case

COURT_ADJ = {"Okresní": ["Okresní", "Okresního", "Okresnímu", "Okresní", "Okresní", "Okresním", "Okresním"],
             "Obvodní": ["Obvodní", "Obvodního", "Obvodnímu", "Obvodní", "Obvodní", "Obvodním", "Obvodním"],
             "Krajský": ["Krajský", "Krajského", "Krajskému", "Krajský", "Krajský", "Krajském", "Krajským"],
             "Městský": ["Městský", "Městského", "Městskému", "Městský", "Městský", "Městském", "Městským"]}
SOUD = ["soud", "soudu", "soudu", "soud", "soude", "soudu", "soudem"]


def court_form(nom, c):
    adj, _, rest = nom.split(" ", 2)
    return "%s %s %s" % (COURT_ADJ[adj][c - 1], SOUD[c - 1], rest)


EU_FORMS = ["Exekutorský úřad", "Exekutorského úřadu", "Exekutorskému úřadu", "Exekutorský úřad",
            "Exekutorský úřade", "Exekutorském úřadu", "Exekutorským úřadem"]


class Case:
    def __init__(self, split, idx, rng, common):
        self.split, self.i, self.rng, self.T = split, idx, rng, split == "test"
        self.R, self.money, self.dates, self.v, self.cars = {}, {}, {}, {}, []
        self.used_streets, self._money_strs = [], [fmt_money(350000)]
        r = rng
        sp = SUR_POOL[split]

        def sur():
            return r.choice(COMMON_SUR) if r.random() < 0.3 else r.choice(sp)

        # --- debtor (povinny) and spouse
        if idx == 0:
            pov = self.person("m", [common[0]])
            man = self.person("f", [common[0]], city=pov.addr)
        elif idx == 1:
            b2 = r.choice(sp)
            pov = self.person("f", [r.choice(sp), b2])
            man = self.person("m", [b2], city=pov.addr)
        elif idx == 2:
            pov = self.foreign("vn_m")
            man = self.foreign("vn_f", city=pov.addr)
        elif idx == 3:
            pov = self.person("f", [r.choice(sp), common[3]], hyphen=True, village=True)
            man = self.person("m", [common[3]], city=pov.addr)
        elif idx == 4:
            pov = self.foreign("ua")
            man = self.person("f" if pov.gender == "m" else "m", [sur()], city=pov.addr)
        else:
            pov = self.person("m", [common[5]], pre="Ing.", post="MBA" if self.T else "")
            man = self.person("f", [common[5]], city=pov.addr)
        self.R["pov"], self.R["man"] = pov, man
        # --- creditor (opravneny)
        self.opr_firm = idx not in (1, 4)
        if self.opr_firm:
            self.R["opr"] = self.firm()
            self.R["oj"] = self.person(r.choice("mf"), [sur()], pre="Ing.")
        else:
            self.R["opr"] = self.person(r.choice("mf"), [common[idx]])
        self.R["adv"] = self.person(r.choice("mf"), [common[2] if idx == 2 else sur()],
                                    pre=r.choice(["JUDr.", "Mgr."]), post=r.choice(["", "", "Ph.D.", "LL.M."]))
        self.eu = EU_CITIES[split][idx]
        self.R["exe"] = self.person(r.choice("mf"), [sur()], pre=r.choice(["Mgr.", "JUDr."]), city_name=self.eu)
        self.R["kan"] = self.person(r.choice("mf"), [sur()], pre="Mgr.", city=self.R["exe"].addr)
        self.R["sou"] = self.person(r.choice("mf"), [sur()], pre=r.choice(["JUDr.", "Mgr."]))
        self.R["vsu"] = self.person(r.choice("mf"), [sur()], pre=r.choice(["Bc.", ""]))
        self.R["svd"] = self.foreign("de") if idx == 4 else self.person(r.choice("mf"), [sur()])
        self.R["refb"] = self.person(r.choice("mf"), [sur()], pre=r.choice(["", "Ing."]))
        self.R["refc"] = self.person("f", [sur()], pre=r.choice(["", "Bc."]))
        self.R["refv"] = self.person(r.choice("mf"), [sur()])
        self.R["uct"] = self.person("f", [sur()])
        self.R["zap"] = self.person(r.choice("mf"), [sur()])
        self.R["spol"] = self.person(r.choice("mf"), [sur()], pre=r.choice(["", "Ing.", "Mgr."]),
                                     post=r.choice(["", "Ph.D."]))
        self.R["zam"] = self.firm()
        self.R["fpov"] = self.firm(name="%s %s" % (male_sur(pov.bases[0])[0].upper(),
                                                   r.choice(["Servis", "Stav", "Trade", "Group"])))
        # --- court and offices: deliberately in the debtor's own town
        okres = pov.addr.okres
        ct = CITY[okres]
        if okres.startswith("Praha"):
            self.court = "Obvodní soud pro Prahu " + okres.split()[1]
        elif okres == "Brno":
            self.court = "Městský soud v Brně"
        else:
            self.court = "Okresní soud v " + ct[1]
        self.ks, self.ku = REGION[ct[6]]
        self.kp = "Katastrální pracoviště " + ("Praha" if okres.startswith("Praha") else
                                               "Brno-město" if okres == "Brno" else okres)
        self.ossz = ("Pražská správa sociálního zabezpečení" if okres.startswith("Praha") else
                     "Městská správa sociálního zabezpečení Brno" if okres == "Brno" else
                     "Okresní správa sociálního zabezpečení " + okres)
        yr = 25 if self.T else 24
        self.v.update(
            sz="%d EX %d/%d" % (r.randint(60, 199), r.randint(1000, 9999), yr),
            szc="%d C %d/%d" % (r.randint(5, 40), r.randint(100, 999), 2000 + yr - 1),
            szexe="%d EXE %d/%d" % (r.randint(5, 40), r.randint(1000, 9999), 2000 + yr),
            vs=str(r.randint(10000000, 99999999)), lv=str(r.randint(100, 4999)),
            parc="%d/%d" % (r.randint(100, 3999), r.randint(1, 40)), oddil=r.choice("CB"),
            vlozka=str(r.randint(10000, 299999)), cak=str(r.randint(10000, 19999)),
            bank=dict(BANKS)[pov.accts[0][2]], bank2=dict(BANKS)[pov.accts[1][2]],
            j0="%d Cdo %d/%d" % (r.randint(20, 33), r.randint(1000, 4999), r.randint(2012, 2022)),
            j1="%d Cdo %d/%d" % (r.randint(20, 33), r.randint(1000, 4999), r.randint(2012, 2022)),
            us="%s ÚS %d/%02d" % (r.choice(["I.", "II.", "III.", "IV."]), r.randint(100, 3999), r.randint(5, 21)),
            sub=["ucet", "mzda", "movite"][idx % 3])
        for _ in range(2):
            c = Car()
            c.brand, c.model = r.choice(CARS)
            c.spz, c.vin, c.year = gen_spz(r), gen_vin(r), r.randint(2006, 2020)
            self.cars.append(c)
        self.timeline()
        self.amounts()

    # ----- builders
    def address(self, city_name=None, village=False):
        r = self.rng
        if village:
            v = r.choice(VILLAGES)
            a = Address(v[0], str(r.randint(3, 180)), v[2], v[0], loc=v[1], village=True)
            a.okres = v[3]
            return a
        c = CITY[city_name] if city_name else r.choice(CITIES)
        street = r.choice([s for s in STREETS[self.split] if s not in self.used_streets] or STREETS[self.split])
        self.used_streets.append(street)
        num = r.choice(["%d/%d" % (r.randint(100, 2999), r.randint(1, 60)), str(r.randint(1, 999)),
                        "%d/%d%s" % (r.randint(100, 2999), r.randint(1, 30), r.choice("abc"))])
        cpart = r.choice(c[3]) if c[3] and r.random() < 0.6 else None
        a = Address(street, num, c[2], c[0], cpart=cpart, dash=c[4], loc=c[1])
        a.okres = c[5]
        return a

    def _fill(self, p, city=None, city_name=None, village=False):
        r = self.rng
        p.birth = date(r.randint(1956, 2001), r.randint(1, 12), r.randint(1, 28))
        p.rc = gen_rc(r, p.birth, p.gender)
        p.addr = city if city is not None else self.address(city_name, village)
        p.tel = gen_phone(r)
        f, s = fold(p.first[0].split()[-1]), fold(p.surs[0][0])
        p.mail = r.choice(["%s.%s", "%s%s", "%s_%s" + str(r.randint(1, 99))]) % (f, s) + "@" + r.choice(MAIL_DOMAINS)
        p.op = "%09d" % r.randint(100000000, 999999999)
        p.pas = "%08d" % r.randint(10000000, 99999999)
        p.ds = gen_ds(r)
        b = r.sample(BANKS, 2)
        p.accts = [gen_account(r, b[0][0]), gen_account(r, b[1][0]), gen_account(r, b[0][0])]
        p.ico = gen_ico(r)
        p.dic = "CZ" + p.rc.replace("/", "")
        return p

    def person(self, g, bases, hyphen=False, pre="", post="", city=None, city_name=None, village=False):
        first = M_FIRST[self.rng.choice(M_POOL)] if g == "m" else fem_first(self.rng.choice(F_POOL))
        surs = [male_sur(b) if g == "m" else female_sur(b) for b in bases]
        p = Person(g, first, surs, hyphen=hyphen, pre=pre, post=post)
        p.bases = bases
        return self._fill(p, city, city_name, village)

    def foreign(self, key, city=None):
        g, fi, su, order, decl = FOREIGN[self.split][key]
        if g == "m" and fi in M_FIRST:
            first = M_FIRST[fi]
        elif g == "f" and order == "fs" and fi.endswith("a"):
            first = fem_first(fi)
        else:
            first = [fi] * 7
        p = Person(g, first, [male_sur(su) if decl else [su] * 7], order=order)
        p.foreign, p.bases = True, [su]
        return self._fill(p, city)

    def firm(self, name=None):
        r = self.rng
        fixed_name = name
        if name is None:
            used = [x.nm for x in self.R.values() if x.firm]
            name = r.choice([f for f in FIRMS[self.split] if f not in used])
        f = Firm(name, *(r.choice(LEGAL) if fixed_name is None else r.choice(LEGAL[:2])))
        f.addr = self.address()
        f.ico = gen_ico(r)
        f.dic = "CZ" + f.ico
        f.ds = gen_ds(r)
        f.accts = [gen_account(r, r.choice(BANKS)[0])]
        f.tel = gen_phone(r)
        f.mail = r.choice(["info", "kancelar", "fakturace", "uctarna"]) + "@" + re.sub(
            r"[^a-z0-9]", "", fold(name)) + ".example.com"
        f.foreign = False
        return f

    def timeline(self):
        r = self.rng
        d = date(2021 + (1 if self.T else 0), r.randint(1, 12), r.randint(10, 28))
        self.dates["orvznik"] = add_months(d, -60, r)
        self.dates["orfunkce"] = add_months(d, -48, r)
        steps = [("smlouva", 0), ("predani", 2), ("splat", 1), ("splat1", 0), ("predzal", 2), ("predzal2", 0),
                 ("pm", 1), ("zaloba", 0), ("pr", 2), ("prm", 1), ("navrh", 1), ("pover", 1), ("vyrozum", 0),
                 ("vyzva", 0), ("dotaz", 1), ("odpb", 0), ("odpc", 0), ("odpv", 0), ("ep", 1), ("kn", 0),
                 ("uhrada", 1), ("mail1", 0), ("mail2", 0), ("uhrada2", 1), ("naklady", 1), ("rozpis", 0),
                 ("prohl", 5), ("drazba", 1)]
        for i, (k, step) in enumerate(steps):
            if i == 0:
                pass
            elif step:
                d = add_months(d, step, r)
            else:
                d = d + timedelta(days=r.randint(3, 9))
                if d.day < 10:
                    d = date(d.year, d.month, 10 + r.randint(0, 5))
                elif d.day > 28:
                    d = date(d.year, d.month, 28)
            self.dates[k] = d

    def amt(self, key, lo, hi=None, exact=None):
        while True:
            h = exact if exact is not None else self.rng.randint(lo * 100, hi * 100)
            s = fmt_money(h)
            if exact is not None or all(s not in o and o not in s for o in self._money_strs):
                self._money_strs.append(s)
                self.money[key] = h
                return h

    def amounts(self):
        a, r, m = self.amt, self.rng, self.money
        jist = a("jist", 15000, 260000)
        a("urok", 0, exact=round(jist * 0.0875 * (self.dates["rozpis"] - self.dates["splat1"]).days / 365))
        a("nalez", 4000, 32000)
        a("poplatek", 0, exact=max(100000, round(jist * 0.05 / 100) * 100))
        a("nop", 3000, 15000)
        odm = a("odmena", 0, exact=max(300000, round(jist * 0.15)))
        m["hv"] = 350000
        a("dph", 0, exact=round((odm + 350000) * 0.21))
        a("nex", 0, exact=odm + 350000 + m["dph"])
        a("uhrada", 1000, 8000)
        a("srazka", 1500, 9000)
        a("zust0", 200, 60000)
        a("zust1", 10, 9000)
        a("mzda", 24000, 52000)
        a("nezab", 0, exact=r.choice([1442500, 1497300, 1563100]))
        a("vc", 1200000, 4800000)
        a("np", 0, exact=round(m["vc"] * 2 / 3))
        a("jistota", 0, exact=round(m["vc"] * 0.1 / 100) * 100)
        a("zk", 0, exact=r.choice([2000000, 10000000, 20000000]))
        a("auto", 30000, 260000)
        a("tv", 2000, 9000)
        a("liska", 300, 2500)
        a("splatka", 1500, 6000)
        a("celkem", 0, exact=m["jist"] + m["urok"] + m["nalez"] + m["nop"] + m["nex"] - m["uhrada"] - m["srazka"])

    # ----- template placeholder evaluation
    def seg(self, ph):
        a = ph.split(":")
        op = a[0]
        r = self.R.get(a[1]) if len(a) > 1 else None
        arg = a[2] if len(a) > 2 else ""
        if op in ("p", "w"):
            return Mark("P", ":".join(a[1:]))
        if op == "v":
            return self.v[a[1]]
        if op == "g":
            m, f = arg.split("|")
            return f if r.gender == "f" else m
        if op in ("n", "o"):
            if r.firm:
                t, p = r.text()
                return Mark("FIRMA", t, p, False)
            t, p = r.name(int(arg), a[3] if len(a) > 3 else "f")
            return Mark("JMENO", t, p, True)
        if op == "f":
            t, p = r.text(caps=arg == "caps")
            return Mark("FIRMA", t, p, False)
        if op == "oid":
            if r.firm:
                return Tpl(["IČO: {ico:%s}, DIČ: {dic:%s}, se sídlem {a:%s:l}", "IČ {ico:%s}, DIČ {dic:%s}, sídlo {a:%s:l}"][self.T] % (a[1], a[1], a[1]))
            return Tpl(["nar. {nar:%s:*}, bytem {a:%s:l}", "datum narození {nar:%s:*}, trvale bytem {a:%s:l}"][
                self.T] % (a[1], a[1]))
        if op == "idd":
            if r.foreign:
                return Tpl(self.rng.choice(["číslo pasu {pas:%s}", "pas č. {pas:%s}", "cestovní pas č. {pas:%s}"])
                           % a[1])
            return Tpl(self.rng.choice(["OP č. {op:%s}", "číslo OP {op:%s}", "č. OP: {op:%s}",
                                        "občanský průkaz č. {op:%s}"]) % a[1])
        person = not r.firm if r is not None else True
        if op == "a":
            t, p = r.addr.render(arg or "l")
            return Mark("ADRESA", t, p, person)
        if op == "rc":
            t = r.rc.replace("/", "") if arg == "ns" else r.rc
            return Mark("RC", t, [t], True)
        if op == "nar":
            t = fmt_date(r.birth, self.rng.randint(0, 2) if arg in ("", "*") else int(arg))
            return Mark("NAROZENI", t, [t], True)
        if op == "tel":
            t = fmt_phone(r.tel, self.rng.randint(0, 3) if arg in ("", "*") else int(arg))
            return Mark("TELEFON", t, [t], person)
        if op == "mail":
            return Mark("EMAIL", r.mail, [r.mail], person)
        if op in ("ucet", "iban"):
            acc = r.accts[int(arg or 0)]
            t = fmt_account(acc) if op == "ucet" else fmt_iban(acc, not (len(a) > 3 and a[3] == "ns"))
            return Mark(op.upper(), t, [t], person)
        if op in ("ico", "dic", "ds"):
            t = getattr(r, op)
            return Mark(op.upper(), t, [t], person)
        if op in ("op", "pas"):
            t = getattr(r, op)
            return Mark("DOKLAD", t, [t], True)
        if op in ("spz", "vin"):
            t = getattr(self.cars[int(a[1])], op)
            if op == "spz" and arg == "ns":
                t = t.replace(" ", "")
            return Mark(op.upper(), t, [t], True)
        if op == "m":
            return Mark("P", fmt_money(self.money[a[1]]))
        if op == "d":
            return Mark("P", fmt_date(self.dates[a[1]], int(arg or 0)))
        if op == "j":
            return Mark("P", self.v[a[1]])
        c = int(a[1]) if len(a) > 1 and a[1].isdigit() else 1
        if op == "c":
            return Mark("P", court_form(self.court, c))
        if op == "k":
            return Mark("P", court_form(self.ks, c))
        if op == "eu":
            return Mark("P", EU_FORMS[c - 1] + " " + self.eu)
        if op == "ku":
            return Mark("P", self.ku if c == 1 else self.ku.replace("Katastrální úřad", "Katastrálního úřadu"))
        if op == "kp":
            return Mark("P", self.kp)
        if op == "ossz":
            return Mark("P", self.ossz)
        raise KeyError(ph)


# --------------------------------------------------------------------------- document model

class Doc:
    def __init__(self, case):
        self.x = case
        self.header = None
        self.blocks = []

    def parse(self, tpl):
        out = []
        for i, chunk in enumerate(re.split(r"\{([^{}]*)\}", tpl)):
            if i % 2 == 0:
                if chunk:
                    out.append(chunk)
                continue
            r = self.x.seg(chunk)
            if isinstance(r, Tpl):
                out.extend(self.parse(r))
            elif isinstance(r, str):
                out.append(r)
            else:
                out.append(r)
        return out

    def hdr(self, tpl):
        self.header = self.parse(tpl)

    def p(self, tpl, a="j", b=False, sz=None, q=False):
        self.blocks.append(("p", self.parse(tpl), dict(a=a, b=b, sz=sz, q=q)))

    def title(self, tpl, sz=13):
        self.p(tpl, a="c", b=True, sz=sz)

    def t(self, rows, head=True):
        self.blocks.append(("t", [[c if isinstance(c, Num) else self.parse(c) for c in row] for row in rows],
                            dict(head=head)))

    def sheet(self, name):
        self.blocks.append(("sheet", name, {}))

    # ----- views
    def segs_iter(self):
        if self.header:
            yield self.header
        for kind, body, _ in self.blocks:
            if kind == "p":
                yield body
            elif kind == "t":
                for row in body:
                    for c in row:
                        if not isinstance(c, Num):
                            yield c

    def marks(self):
        return [s for segs in self.segs_iter() for s in segs if isinstance(s, Mark)]

    @staticmethod
    def stext(segs):
        return "".join(s if isinstance(s, str) else s.text for s in segs)

    def text(self):
        return "\n".join(self.stext(s) for s in self.segs_iter())


class Mail:
    """E-mail: header lines, body and attachments, each a Doc (for manifest and checks)."""

    def __init__(self, case, when):
        self.x, self.date = case, when
        self.head, self.body = Doc(case), Doc(case)
        self.atts, self.hdrs = [], {}

    def addr(self, field, disp_tpl, role):
        segs = self.head.parse(disp_tpl)
        r = self.x.R[role]
        em = Mark("EMAIL", r.mail, [r.mail], not r.firm)
        self.head.blocks.append(("p", [field + ": "] + segs + [" <", em, ">"], dict(a="l", b=False, sz=None, q=False)))
        self.hdrs.setdefault(field, []).append(MailAddress(display_name=Doc.stext(segs), addr_spec=r.mail))

    def subject(self, tpl):
        segs = self.head.parse(tpl)
        self.head.blocks.append(("p", ["Subject: "] + segs, dict(a="l", b=False, sz=None, q=False)))
        self.subj = Doc.stext(segs)

    def marks(self):
        return self.head.marks() + self.body.marks() + [m for _, _, d in self.atts for m in d.marks()]

    def text(self):
        return "\n".join([self.head.text(), self.body.text()] + [d.text() for _, _, d in self.atts])


# --------------------------------------------------------------------------- rendering

NOWRAP_MAX = 42
CSS = """body{font-family:%s;font-size:10.5pt;line-height:1.25}
p{margin:0 0 6pt 0;text-align:justify}
.hdr{font-size:8.5pt;text-align:left;border-bottom:1px solid #000;padding-bottom:3pt;margin-bottom:14pt}
table{border-collapse:collapse;width:100%%;margin:2pt 0 9pt 0}
td{border:1px solid #000;padding:2pt 4pt;font-size:9.5pt;vertical-align:top;text-align:left}
"""


def _nw(t):
    return '<span style="white-space:nowrap">%s</span>' % html.escape(t)


def seg_html(s):
    if isinstance(s, str):
        return html.escape(s).replace("\n", "<br/>")
    out = []
    for line in s.text.split("\n"):
        if len(line) <= NOWRAP_MAX or not s.parts:
            out.append(_nw(line))
            continue
        pos, buf = 0, ""
        for p in s.parts:  # keep every part on one line, allow breaks between parts
            k = line.find(p, pos)
            if k >= 0:
                buf += html.escape(line[pos:k]) + _nw(p)
                pos = k + len(p)
        out.append(buf + html.escape(line[pos:]))
    return "<br/>".join(out)


def to_html(doc):
    h = []
    if doc.header:
        h.append('<p class="hdr">%s</p>' % "".join(map(seg_html, doc.header)))
    for kind, body, o in doc.blocks:
        if kind == "p":
            st = "text-align:%s;" % {"j": "justify", "l": "left", "c": "center", "r": "right"}[o["a"]]
            st += "font-weight:bold;" if o["b"] else ""
            st += "font-size:%spt;" % o["sz"] if o["sz"] else ""
            h.append('<p style="%s">%s</p>' % (st, "".join(map(seg_html, body))))
        elif kind == "t":
            rows = []
            for i, row in enumerate(body):
                rows.append("<tr>%s</tr>" % "".join(
                    "<td%s>%s</td>" % (' style="font-weight:bold"' if o["head"] and i == 0 else "",
                                       html.escape(str(c)) if isinstance(c, Num) else "".join(map(seg_html, c)))
                    for c in row))
            h.append("<table>%s</table>" % "".join(rows))
    return "".join(h)


def pdf_meta(d):
    d.set_metadata({"title": "", "author": "", "subject": "", "keywords": "", "creator": "SpisRedakt eval_cs",
                    "producer": "PyMuPDF", "creationDate": "D:20240101000000Z", "modDate": "D:20240101000000Z"})


def html_to_pdf(body, font):
    buf = io.BytesIO()
    w = fitz.DocumentWriter(buf)
    st = fitz.Story(html=body, user_css=CSS % font)
    mb = fitz.paper_rect("a4")
    more = 1
    while more:
        dev = w.begin_page(mb)
        more, _ = st.place(mb + (57, 50, -57, -50))
        st.draw(dev)
        w.end_page()
    w.close()
    d = fitz.open("pdf", buf.getvalue())
    pdf_meta(d)
    d.subset_fonts()
    return d.tobytes(garbage=4, deflate=True, no_new_id=True)


def pdf_text(b):
    with fitz.open("pdf", b) as d:
        return "\n".join(p.get_text(flags=fitz.TEXT_MEDIABOX_CLIP) for p in d)


def raster(pdf_bytes, rng, dpi, tint):
    ims = []
    with fitz.open("pdf", pdf_bytes) as d:
        for page in d:
            pix = page.get_pixmap(dpi=dpi, colorspace=fitz.csGRAY)
            im = Image.frombytes("L", (pix.width, pix.height), pix.samples)
            im = im.rotate(rng.uniform(0.12, 0.45) * rng.choice((-1, 1)), resample=Image.BICUBIC, fillcolor=255)
            if tint:
                im = im.point(lambda v: int(v * 0.92) + 12)  # paper tone
            px = im.load()
            for _ in range(im.width * im.height // 5000):  # dust specks
                px[rng.randrange(im.width), rng.randrange(im.height)] = rng.randint(70, 190)
            ims.append(im)
    return ims


def to_tiff(ims, dpi, g4):
    frames = [im.point(lambda v: 255 if v > 165 else 0).convert("1", dither=Image.Dither.NONE) for im in ims] \
        if g4 else ims
    buf = io.BytesIO()
    frames[0].save(buf, format="TIFF", save_all=True, append_images=frames[1:],
                   compression="group4" if g4 else "tiff_lzw", dpi=(dpi, dpi))
    return buf.getvalue()


def to_scan_pdf(ims, dpi):
    out = fitz.open()
    for im in ims:
        b = io.BytesIO()
        im.save(b, "JPEG", quality=55, dpi=(dpi, dpi))
        pg = out.new_page(width=595.28, height=841.89)
        pg.insert_image(pg.rect, stream=b.getvalue())
    pdf_meta(out)
    return out.tobytes(garbage=4, deflate=True, no_new_id=True)


def zip_bytes(files):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        for name, data in files:
            zi = zipfile.ZipInfo(name, ZIP_DT)
            zi.compress_type, zi.create_system, zi.external_attr = zipfile.ZIP_DEFLATED, 0, 0o644 << 16
            z.writestr(zi, data)
    return b.getvalue()


def normalize_zip(data):
    z = zipfile.ZipFile(io.BytesIO(data))
    return zip_bytes([(i.filename, z.read(i.filename)) for i in z.infolist()])


ALIGN = {"j": WD_ALIGN_PARAGRAPH.JUSTIFY, "l": WD_ALIGN_PARAGRAPH.LEFT, "c": WD_ALIGN_PARAGRAPH.CENTER,
         "r": WD_ALIGN_PARAGRAPH.RIGHT}


def _runs(par, segs, bold=False, size=None):
    for s in segs:
        r = par.add_run(s if isinstance(s, str) else s.text)  # "\n" becomes a line break
        if bold:
            r.bold = True
        if size:
            r.font.size = Pt(size)


def to_docx(doc, font):
    d = docx.Document()
    d.styles["Normal"].font.name = font
    d.styles["Normal"].font.size = Pt(10.5)
    sec = d.sections[0]
    sec.page_width, sec.page_height = Cm(21), Cm(29.7)
    sec.left_margin = sec.right_margin = Cm(2.2)
    sec.top_margin = sec.bottom_margin = Cm(2)
    if doc.header:
        _runs(sec.header.paragraphs[0], doc.header, size=8)
    for kind, body, o in doc.blocks:
        if kind == "p":
            par = d.add_paragraph()
            par.alignment = ALIGN[o["a"]]
            _runs(par, body, o["b"], o["sz"])
        elif kind == "t":
            tb = d.add_table(rows=len(body), cols=max(len(r) for r in body))
            tb.style = "Table Grid"
            for i, row in enumerate(body):
                for j, c in enumerate(row):
                    _runs(tb.cell(i, j).paragraphs[0], [str(c)] if isinstance(c, Num) else c, o["head"] and i == 0)
            d.add_paragraph()
    cp = d.core_properties
    cp.author = cp.last_modified_by = cp.title = cp.subject = cp.keywords = cp.comments = cp.category = ""
    cp.created = cp.modified = datetime(2024, 1, 1)
    cp.revision = 1
    b = io.BytesIO()
    d.save(b)
    return normalize_zip(b.getvalue())


def _col(n):
    s = ""
    n += 1
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def _x(t):
    return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


NS_MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
NS_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
XML_HEAD = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'


def to_xlsx(doc, shared):
    sheets, cur = [], None
    for kind, body, o in doc.blocks:
        if kind == "sheet":
            cur = (body, [])
            sheets.append(cur)
            continue
        if cur is None:
            cur = ("List1", [])
            sheets.append(cur)
        if kind == "p":
            cur[1].append([(Doc.stext(body), 1 if o["b"] else 0)])
        else:
            for i, row in enumerate(body):
                cur[1].append([(c.v, 2) if isinstance(c, Num) else (Doc.stext(c), 1 if o["head"] and i == 0 else 0)
                               for c in row])
            cur[1].append([])
    sst, sidx = [], {}
    files, ws_names = [], []
    for si, (name, rows) in enumerate(sheets):
        widths = {}
        xr = []
        for ri, row in enumerate(rows):
            cells = []
            for ci, (v, s) in enumerate(row):
                ref = "%s%d" % (_col(ci), ri + 1)
                if isinstance(v, float) or isinstance(v, int):
                    cells.append('<c r="%s" s="%d"><v>%r</v></c>' % (ref, s, float(v)))
                    widths[ci] = max(widths.get(ci, 0), 14)
                    continue
                if not v:
                    continue
                widths[ci] = max(widths.get(ci, 0), min(60, max(len(l) for l in v.split("\n")) + 2))
                if shared:
                    if v not in sidx:
                        sidx[v] = len(sst)
                        sst.append(v)
                    cells.append('<c r="%s" t="s" s="%d"><v>%d</v></c>' % (ref, s, sidx[v]))
                else:
                    cells.append('<c r="%s" t="inlineStr" s="%d"><is><t xml:space="preserve">%s</t></is></c>'
                                 % (ref, s, _x(v)))
            xr.append('<row r="%d">%s</row>' % (ri + 1, "".join(cells)))
        cols = "".join('<col min="%d" max="%d" width="%d" customWidth="1"/>' % (c + 1, c + 1, w)
                       for c, w in sorted(widths.items()))
        files.append(("xl/worksheets/sheet%d.xml" % (si + 1), XML_HEAD + '<worksheet xmlns="%s"><cols>%s</cols>'
                      '<sheetData>%s</sheetData></worksheet>' % (NS_MAIN, cols, "".join(xr))))
        ws_names.append(name)
    n = len(ws_names)
    ct = ['<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>',
          '<Default Extension="xml" ContentType="application/xml"/>',
          '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.'
          'spreadsheetml.sheet.main+xml"/>',
          '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.'
          'spreadsheetml.styles+xml"/>']
    ct += ['<Override PartName="/xl/worksheets/sheet%d.xml" ContentType="application/vnd.openxmlformats-'
           'officedocument.spreadsheetml.worksheet+xml"/>' % (i + 1) for i in range(n)]
    rels = ['<Relationship Id="rId%d" Type="%s/worksheet" Target="worksheets/sheet%d.xml"/>' % (i + 1, NS_REL, i + 1)
            for i in range(n)]
    rels.append('<Relationship Id="rId%d" Type="%s/styles" Target="styles.xml"/>' % (n + 1, NS_REL))
    if shared:
        ct.append('<Override PartName="/xl/sharedStrings.xml" ContentType="application/vnd.openxmlformats-'
                  'officedocument.spreadsheetml.sharedStrings+xml"/>')
        rels.append('<Relationship Id="rId%d" Type="%s/sharedStrings" Target="sharedStrings.xml"/>' % (n + 2, NS_REL))
        files.append(("xl/sharedStrings.xml", XML_HEAD + '<sst xmlns="%s" count="%d" uniqueCount="%d">%s</sst>' % (
            NS_MAIN, len(sst), len(sst), "".join('<si><t xml:space="preserve">%s</t></si>' % _x(s) for s in sst))))
    styles = ('<styleSheet xmlns="%s"><numFmts count="1"><numFmt numFmtId="164" formatCode="#,##0.00\\ '
              '&quot;Kč&quot;"/></numFmts><fonts count="2"><font><sz val="11"/><name val="Calibri"/></font>'
              '<font><b/><sz val="11"/><name val="Calibri"/></font></fonts><fills count="2"><fill><patternFill '
              'patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill></fills><borders '
              'count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders><cellStyleXfs '
              'count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs><cellXfs count="3">'
              '<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/><xf numFmtId="0" fontId="1" '
              'fillId="0" borderId="0" xfId="0" applyFont="1"/><xf numFmtId="164" fontId="0" fillId="0" '
              'borderId="0" xfId="0" applyNumberFormat="1"/></cellXfs></styleSheet>') % NS_MAIN
    wb = XML_HEAD + '<workbook xmlns="%s" xmlns:r="%s"><sheets>%s</sheets></workbook>' % (
        NS_MAIN, NS_REL, "".join('<sheet name="%s" sheetId="%d" r:id="rId%d"/>' % (_x(nm), i + 1, i + 1)
                                 for i, nm in enumerate(ws_names)))
    pre = [("[Content_Types].xml", XML_HEAD + '<Types xmlns="http://schemas.openxmlformats.org/package/2006/'
            'content-types">%s</Types>' % "".join(ct)),
           ("_rels/.rels", XML_HEAD + '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/'
            'relationships"><Relationship Id="rId1" Type="%s/officeDocument" Target="xl/workbook.xml"/>'
            '</Relationships>' % NS_REL),
           ("xl/workbook.xml", wb),
           ("xl/_rels/workbook.xml.rels", XML_HEAD + '<Relationships xmlns="http://schemas.openxmlformats.org/'
            'package/2006/relationships">%s</Relationships>' % "".join(rels)),
           ("xl/styles.xml", XML_HEAD + styles)]
    return zip_bytes([(nm, s.encode("utf-8")) for nm, s in pre + files])


def mail_body(doc):
    out, prev_q = "", None
    for kind, body, o in doc.blocks:
        t = Doc.stext(body)
        if o["q"]:
            t = "\n".join("> " + ln for ln in t.split("\n"))
        if prev_q is not None:
            out += "\n>\n" if (prev_q and o["q"]) else "\n\n"
        out, prev_q = out + t, o["q"]
    return out + "\n"


def to_eml(m, tag, b64, font):
    msg = EmailMessage()
    msg["From"] = m.hdrs["From"][0]
    msg["To"] = m.hdrs["To"]
    if "Cc" in m.hdrs:
        msg["Cc"] = m.hdrs["Cc"]
    msg["Subject"] = m.subj
    msg["Date"] = email.utils.format_datetime(m.date)
    msg["Message-ID"] = "<%s@posta.example.com>" % tag
    msg.set_content(mail_body(m.body), cte="base64" if b64 else "quoted-printable")
    for fname, kind, d in m.atts:
        if kind == "txt":
            msg.add_attachment(mail_body(d), subtype="plain", filename=fname, cte="base64")
        else:
            msg.add_attachment(html_to_pdf(to_html(d), font), maintype="application", subtype="pdf", filename=fname)
    if msg.is_multipart():
        msg.set_boundary("=_SpisRedakt_" + tag.replace(".", "_"))
    return msg.as_bytes(policy=email.policy.SMTP)


# --------------------------------------------------------------------------- document templates
# Placeholders: see Case.seg. {n:ROLE:CASE[:STYLE]} name, {a:ROLE:FORM} address, {p:...} protected text.

def exe_hdr(x, d):
    if not x.T:
        d.hdr("{eu:1} – {n:exe:1:t}, {g:exe:soudní exekutor|soudní exekutorka}, {a:exe:l}, tel.: {tel:exe:0}, "
              "e-mail: {mail:exe}, ID DS: {ds:exe}")
    else:
        d.hdr("{g:exe:Soudní exekutor|Soudní exekutorka} {n:exe:1:t}\n{eu:1}\nsídlo {a:exe:l} | telefon "
              "{tel:exe:3} | datová schránka {ds:exe}")


def exe_sig(x, d):
    if not x.T:
        d.p("otisk razítka", a="l")
        d.p("{n:exe:1:t}\n{g:exe:soudní exekutor|soudní exekutorka}\n{eu:1}", a="r")
    else:
        d.p("{n:kan:1:t}, {g:kan:exekutorský kandidát|exekutorská kandidátka}\n{g:kan:pověřený|pověřená} "
            "{g:exe:soudním exekutorem|soudní exekutorkou} {n:exe:7:t}", a="r")


def doc_zaloba(x, d):
    if not x.T:
        d.hdr("{n:adv:1:t}, {g:adv:advokát|advokátka}, se sídlem {a:adv:l}, tel. {tel:adv:0}, e-mail: {mail:adv}, "
              "ID DS: {ds:adv}")
        d.p("{c:1}", a="l", b=True)
        d.p("Žalobce: {o:opr:1}, {oid:opr}", a="l")
        d.p("{g:opr:zastoupen|zastoupena}: {n:adv:7:t}, {g:adv:advokátem|advokátkou}, se sídlem {a:adv:l}", a="l")
        d.p("{g:pov:Žalovaný|Žalovaná}: {n:pov:1}, nar. {nar:pov:0}, bytem\n{a:pov:ml}", a="l")
        d.title("Žaloba o zaplacení {m:jist} s příslušenstvím")
        d.p("I.", a="c", b=True)
        if x.opr_firm:
            d.p("Žalobce a {g:pov:žalovaný|žalovaná} uzavřeli dne {d:smlouva} smlouvu o dílo, jejímž předmětem byla "
                "rekonstrukce rodinného domu na adrese {a:pov:l}. Dílo bylo předáno dne {d:predani}. Při předání "
                "byl{g:svd:|a} {g:svd:přítomen|přítomna} {g:svd:soused|sousedka} {n:svd:1}, {g:svd:který|která} potvrdí, "
                "že místní {w:kovář} opravil vrata ještě týž den.")
        else:
            d.p("Žalobce poskytl {g:pov:žalovanému|žalované} dne {d:smlouva} zápůjčku na základě písemné smlouvy, "
                "která byla podepsána v bytě {g:pov:žalovaného|žalované} na adrese {a:pov:l} za přítomnosti "
                "{g:svd:svědka|svědkyně} {n:svd:2}. Ten den si {g:svd:svědek|svědkyně} pamatuje i proto, že "
                "místní {w:kovář} opravil vrata domu.")
        d.p("II.", a="c", b=True)
        d.p("Částka {m:jist} byla splatná dne {d:splat}. {g:pov:Žalovaný|Žalovaná} {n:pov:1:s} však přes opakované "
            "urgence ničeho neuhradil{g:pov:|a}. Předžalobní výzvu ze dne {d:predzal} převzal{g:man:|a} dne "
            "{d:predzal2} {g:man:manžel|manželka} {g:pov:žalovaného|žalované} {n:man:1}, {g:man:který|která} "
            "telefonicky z čísla {tel:man:1} sdělil{g:man:|a}, že {g:pov:žalovaný|žalovaná} nyní bydlí v {a:pov:loc}.")
        d.p("III.", a="c", b=True)
        d.p("Nárok žalobce vyplývá z " + ("{p:§ 2586 zákona č. 89/2012 Sb.}" if x.opr_firm else
                                         "{p:§ 2390 zákona č. 89/2012 Sb.}") +
            ", nárok na úrok z prodlení z {p:§ 1970 zákona č. 89/2012 Sb.} ve spojení s "
            "{p:nařízením vlády č. 351/2013 Sb.} Žalobce odkazuje na rozsudek Nejvyššího soudu sp. zn. {j:j0} a na "
            "nález Ústavního soudu sp. zn. {j:us}.")
        d.p("Důkazy: smlouva ze dne {d:smlouva}, předžalobní výzva, výslech {g:svd:svědka|svědkyně} {n:svd:2:t}, "
            "bytem {a:svd:l}, tel. {tel:svd:2}.")
        d.p("IV.", a="c", b=True)
        d.p("Žalobce navrhuje, aby soud vydal tento rozsudek: {g:pov:Žalovaný|Žalovaná} je {g:pov:povinen|povinna} "
            "zaplatit žalobci částku {m:jist} s úrokem z prodlení ve výši 8,75 % ročně od {d:splat1} do zaplacení "
            "a náhradu nákladů řízení k rukám {n:adv:2:t}, {g:adv:advokáta|advokátky}, do tří dnů od právní moci "
            "rozsudku.")
        d.p("Dne {d:zaloba}", a="l")
        d.p("{o:opr:1}\n{g:opr:zastoupen|zastoupena} {n:adv:7:t}", a="r")
        d.p("Přílohy: plná moc ze dne {d:pm}, smlouva, předžalobní výzva, doklad o zaplacení soudního poplatku ve "
            "výši {m:poplatek}", a="l")
    else:
        d.hdr("Advokátní kancelář {n:adv:2:ts} | {a:adv:l} | {mail:adv} | {tel:adv:3}")
        d.p("Adresát: {c:1}", a="l")
        d.t([["Účastník", "Údaje"], ["Žalobce", "{o:opr:1}, {oid:opr}"],
             ["Právní zástupce", "{n:adv:1:t}, ev. č. ČAK {v:cak}, ID DS {ds:adv}"],
             ["{g:pov:Žalovaný|Žalovaná}", "{n:pov:1:t}, r. č. {rc:pov}, trvale bytem {a:pov:l}, {idd:pov}"]])
        d.title("Žalobní návrh na zaplacení částky {m:jist}")
        if x.opr_firm:
            d.p("1. Mezi žalobcem a {g:pov:žalovaným|žalovanou} {n:pov:7} byla dne {d:smlouva} uzavřena kupní "
                "smlouva na dodávku stavebního materiálu. Materiál byl dne {d:predani} složen na pozemku "
                "{g:pov:žalovaného|žalované} v obci {a:pov:city}; převzetí potvrdil{g:svd:|a} {n:svd:1:i}.")
        else:
            d.p("1. Žalobce a {g:pov:žalovaný|žalovaná} {n:pov:1} uzavřeli dne {d:smlouva} smlouvu o zápůjčce. "
                "Peníze byly předány dne {d:predani} v obci {a:pov:city}; předání viděl{g:svd:|a} {n:svd:1:i}.")
        d.p("2. Dlužná částka {m:jist} měla být uhrazena nejpozději dne {d:splat}. Do dnešního dne nebyla uhrazena "
            "ani zčásti. {g:pov:Pan|Paní} {n:pov:1:s} na výzvy nereagoval{g:pov:|a}; podle "
            "{g:pov:jeho manželky|jejího manžela} {n:man:2:i} se zdržuje převážně v {a:pov:loc}.")
        d.p("3. Žalobce se domáhá zaplacení podle {p:§ 2085 zákona č. 89/2012 Sb.} a úroku z prodlení podle "
            "{p:§ 1970 téhož zákona}. Na věc dopadá i závěr rozsudku sp. zn. {j:j1}.")
        d.p("4. K důkazu žalobce navrhuje výslech {g:svd:svědka|svědkyně} {n:svd:2:sf}, tel. {tel:svd:0}, "
            "{g:svd:který|která} potvrdí, že při předání byl na místě také {w:kovář} ze sousedství, který tou dobou "
            "opravoval vrata.")
        d.p("Navrhovaný výrok: {g:pov:Žalovaný|Žalovaná} {n:pov:1:s} je {g:pov:povinen|povinna} do tří dnů od "
            "právní moci rozsudku zaplatit žalobci {m:jist} spolu s úrokem z prodlení od {d:splat1} do zaplacení a "
            "nahradit žalobci náklady řízení.")
        d.p("Datum podání: {d:zaloba}", a="l")
        d.p("V zastoupení: {n:adv:1:t}", a="r")


def doc_plna_moc(x, d):
    if not x.T:
        d.title("PLNÁ MOC", 15)
        if x.opr_firm:
            d.p("Zmocnitel: {f:opr}, {oid:opr}, jednající {n:oj:7:t}, {g:oj:jednatelem|jednatelkou}")
        else:
            d.p("Zmocnitel: {n:opr:1}, nar. {nar:opr:1}, bytem {a:opr:l}, {idd:opr}")
        d.p("tímto zmocňuje {n:adv:4:t}, {g:adv:advokáta|advokátku} se sídlem {a:adv:l}, ev. č. ČAK {v:cak}, aby "
            "zmocnitele zastupoval{g:adv:|a} ve všech věcech souvisejících s vymáháním pohledávky za "
            "{g:pov:dlužníkem|dlužnicí} {n:pov:7}, nar. {nar:pov:2}, bytem {a:pov:l}, a to v řízení nalézacím před "
            "{c:7} i v řízení exekučním.")
        d.p("Zmocněnec je oprávněn podávat návrhy, uzavírat smíry, vzdávat se nároků a přijímat plnění, zejména na "
            "účet č. {ucet:opr:0}. Plná moc se uděluje v rozsahu podle {p:§ 25 odst. 1 o.s.ř.}")
        d.p("Dne {d:pm}", a="l")
        d.p("......................................\n{o:opr:1}" + ("\n{n:oj:1:t}, jednatel" if x.opr_firm else ""),
            a="r")
        d.p("Plnou moc v plném rozsahu přijímám.", a="l")
        d.p("......................................\n{n:adv:1:t}", a="r")
    else:
        d.title("Plná moc k zastupování", 14)
        if x.opr_firm:
            d.p("Společnost {f:opr}, IČ {ico:opr}, DIČ {dic:opr}, se sídlem\n{a:opr:ml}\nzastoupená "
                "{g:oj:jednatelem|jednatelkou} {n:oj:7}, uděluje", a="l")
        else:
            d.p("Já, {g:opr:níže podepsaný|níže podepsaná} {n:opr:1}, r. č. {rc:opr}, bytem\n{a:opr:ml}\nuděluji",
                a="l")
        d.p("plnou moc {g:adv:advokátovi|advokátce} {n:adv:3:t}, sídlo {a:adv:l}, ID DS {ds:adv}, k zastupování ve "
            "věci vymáhání dluhu {g:pov:povinného|povinné} {n:pov:2:c}, r. č. {rc:pov:ns}, včetně podání návrhu na "
            "nařízení exekuce u {c:2}.")
        d.p("Zmocněnec je oprávněn činit veškeré úkony, přijímat doručované písemnosti i plnění. Zmocnění zahrnuje "
            "i oprávnění dát se zastoupit dalším advokátem ({p:§ 28 o.s.ř.}).")
        d.p("Datum: {d:pm}", a="l")
        d.p("podpis zmocnitele: ...............................", a="r")
        d.p("Zmocnění přijímám: {n:adv:1:ts} ...............................", a="r")


def doc_platebni_rozkaz(x, d):
    if not x.T:
        d.p("{c:1}", a="c", b=True, sz=13)
        d.p("č. j. {v:szc}-12", a="r")
        d.title("PLATEBNÍ ROZKAZ")
        d.p("{c:1} rozhodl {g:vsu:vyšším soudním úředníkem|vyšší soudní úřednicí} {n:vsu:7:t} ve věci žalobce: "
            "{o:opr:1}, {oid:opr}, zastoupeného {n:adv:7:t}, {g:adv:advokátem|advokátkou} se sídlem {a:adv:l}, "
            "proti {g:pov:žalovanému|žalované}: {n:pov:3}, nar. {nar:pov:0}, bytem {a:pov:l}, o zaplacení "
            "{m:jist} s příslušenstvím, takto:")
        d.p("{g:pov:Žalovanému|Žalované} {n:pov:3} se ukládá, aby do 15 dnů od doručení tohoto platebního rozkazu "
            "zaplatil{g:pov:|a} žalobci částku {m:jist} s úrokem z prodlení ve výši 8,75 % ročně z této částky od "
            "{d:splat1} do zaplacení a náhradu nákladů řízení ve výši {m:nalez} k rukám {n:adv:2:t}, "
            "{g:adv:advokáta|advokátky}, nebo aby v téže lhůtě podal{g:pov:|a} odpor u soudu, který platební "
            "rozkaz vydal.")
        d.p("Odůvodnění:", b=True)
        d.p("Žalobce se žalobou podanou dne {d:zaloba} domáhal zaplacení částky {m:jist} ze smlouvy ze dne "
            "{d:smlouva}. Protože nárok byl doložen listinnými důkazy, soud postupoval podle "
            "{p:§ 172 odst. 1 o.s.ř.} O nákladech řízení rozhodl podle {p:§ 142 odst. 1 o.s.ř.}; zaplacený soudní "
            "poplatek činí {m:poplatek}.")
        d.p("Poučení:", b=True)
        d.p("Proti tomuto platebnímu rozkazu lze podat odpor do 15 dnů ode dne jeho doručení k {c:3}. Odpor musí "
            "být odůvodněn ({p:§ 174a o.s.ř.}). Nepodá-li {g:pov:žalovaný|žalovaná} {n:pov:1:s} včas odpor, má "
            "platební rozkaz účinky pravomocného rozsudku a může být vykonán podle {p:zákona č. 120/2001 Sb.}")
        d.p("Dne {d:pr}", a="l")
        d.p("{n:vsu:1:t} v. r.\n{g:vsu:vyšší soudní úředník|vyšší soudní úřednice}", a="r")
        d.p("Za správnost vyhotovení: {n:zap:1}", a="l")
    else:
        d.p("Č. j.: {v:szc}-9", a="r")
        d.p("{c:1}", a="c", b=True)
        d.title("Platební rozkaz")
        d.p("{g:sou:Soudce|Soudkyně} {c:2} {n:sou:1:t} vydal{g:sou:|a} v právní věci žalobce {o:opr:2}, {oid:opr}, "
            "právně zastoupeného {n:adv:7:ts}, proti {g:pov:žalovanému|žalované} {n:pov:3:t}, r. č. {rc:pov}, "
            "posledním známým pobytem\n{a:pov:ml}\npro zaplacení {m:jist} s příslušenstvím tento")
        d.p("platební rozkaz:", a="c", b=True)
        d.p("I. {g:pov:Žalovaný|Žalovaná} je {g:pov:povinen|povinna} zaplatit žalobci do 15 dnů ode dne doručení "
            "částku {m:jist} s úrokem z prodlení od {d:splat1} do zaplacení ve výši stanovené "
            "{p:nařízením vlády č. 351/2013 Sb.}, anebo v téže lhůtě podat odpor.")
        d.p("II. {g:pov:Žalovaný|Žalovaná} je {g:pov:povinen|povinna} zaplatit žalobci na náhradě nákladů řízení "
            "{m:nalez} do 15 dnů ode dne doručení k rukám zástupce žalobce.")
        d.p("Poučení: Odpor se podává písemně u {c:2} ve lhůtě 15 dnů od doručení ({p:§ 173 odst. 1 o.s.ř.}). "
            "Jestliže {g:pov:žalovaný|žalovaná} {n:pov:1:s} podá včas odpor, platební rozkaz se tím ruší. "
            "Doručuje se: {n:adv:3:t}; {n:pov:3:i}.")
        d.p("Dne {d:pr}", a="l")
        d.p("{n:sou:1:t} v. r.", a="r")
        d.p("Za správnost: {n:zap:1:sf}", a="l")


def doc_vypis_or(x, d):
    if not x.T:
        d.title("Výpis z obchodního rejstříku", 13)
        d.p("vedeného {k:7}, oddíl {v:oddil}, vložka {v:vlozka}", a="c")
        d.t([["Datum vzniku a zápisu:", "{d:orvznik:2}"],
             ["Spisová značka:", "{v:oddil} {v:vlozka} vedená u {k:2}"],
             ["Obchodní firma:", "{f:fpov}"], ["Sídlo:", "{a:fpov:l}"], ["Identifikační číslo:", "{ico:fpov}"],
             ["Právní forma:", "Společnost s ručením omezeným"],
             ["Předmět podnikání:", "Výroba, obchod a služby neuvedené v přílohách 1 až 3 živnostenského zákona"],
             ["Statutární orgán:", "jednatel:\n{n:pov:1:C}, dat. nar. {nar:pov:2}\n{a:pov:l}\n"
                                   "Den vzniku funkce: {d:orfunkce:2}"],
             ["Způsob jednání:", "Jednatel zastupuje společnost samostatně."],
             ["Společníci:", "Společník: {n:pov:1:C}, dat. nar. {nar:pov:2}\n{a:pov:l}\nObchodní podíl: 50 %"],
             ["", "Společník: {n:spol:1:C}, dat. nar. {nar:spol:2}\n{a:spol:l}\nObchodní podíl: 50 %"],
             ["Základní kapitál:", "{m:zk}"]], head=False)
        d.p("Údaje platné ke dni: {d:dotaz:2} 06:00", a="l")
        d.p("Tento výpis byl vyhotoven pro potřeby exekučního řízení.", a="l")
    else:
        d.title("Úplný výpis z obchodního rejstříku", 13)
        d.p("Spisová značka: {v:oddil} {v:vlozka}, {k:1}", a="l")
        d.p("zapsáno: {d:orvznik}", a="l")
        d.p("Obchodní firma: {f:fpov:caps}", a="l")
        d.p("Sídlo: {a:fpov:ml}", a="l")
        d.p("Identifikační číslo osoby: {ico:fpov}", a="l")
        d.p("Statutární orgán – jednatel: {n:pov:1:c}, nar. {nar:pov:0}, bydliště:\n{a:pov:ml}", a="l")
        d.p("den vzniku funkce: {d:orfunkce}", a="l")
        d.p("Prokura: {n:man:1:C}, dat. nar. {nar:man:1}, {a:man:l}", a="l")
        d.p("Společník: {n:spol:1:t}, nar. {nar:spol:0}, {a:spol:l}; vklad {m:zk}, splaceno 100 %", a="l")
        d.p("Ostatní skutečnosti: Společnost nemá zaměstnance; účetnictví vede {n:uct:1:f}.", a="l")
        d.p("Výpis vyhotoven dne {d:dotaz}.", a="l")


def doc_pov(x, d):
    if not x.T:
        d.p("{c:1}", a="c", b=True, sz=13)
        d.p("č. j. {v:szexe}-8", a="r")
        d.title("POVĚŘENÍ")
        d.p("{c:1} jako exekuční soud podle {p:§ 43a odst. 3 zákona č. 120/2001 Sb.}, exekuční řád, pověřuje "
            "provedením exekuce {g:exe:soudního exekutora|soudní exekutorku} {n:exe:4:t}, {eu:1}, kterou navrhl "
            "oprávněný {o:opr:1}, {oid:opr}, zastoupený {n:adv:7:t}, proti {g:pov:povinnému|povinné} {n:pov:3}, "
            "nar. {nar:pov:1}, bytem {a:pov:l}, na základě exekučního titulu – platebního rozkazu {c:2} ze dne "
            "{d:pr}, č. j. {v:szc}-12, který nabyl právní moci dne {d:prm}, k vymožení povinnosti zaplatit "
            "{m:jist} s příslušenstvím.")
        d.p("Odůvodnění:", b=True)
        d.p("Exekuční soud obdržel dne {d:navrh} žádost {g:exe:soudního exekutora|soudní exekutorky} {n:exe:2:ts} "
            "o pověření k provedení exekuce. Soud neshledal důvody pro zamítnutí návrhu "
            "({p:§ 44 odst. 2 exekučního řádu}).")
        d.p("Poučení: Proti tomuto pověření není odvolání přípustné. {g:pov:Povinný|Povinná} může podat návrh na "
            "zastavení exekuce podle {p:§ 268 o.s.ř.}")
        d.p("Dne {d:pover}", a="l")
        d.p("{n:sou:1:t}\n{g:sou:soudce|soudkyně}", a="r")
    else:
        d.p("{c:1}", a="l", b=True)
        d.p("Spisová značka: {v:szexe}", a="r")
        d.title("USNESENÍ")
        d.p("{c:1} rozhodl {g:sou:soudcem|soudkyní} {n:sou:7:t} v exekuční věci oprávněného: {o:opr:2}, "
            "{oid:opr}, proti {g:pov:povinnému|povinné}: {n:pov:3:c}, {oid:pov}, o návrhu na nařízení exekuce, "
            "takto:")
        d.p("I. Exekuce se nařizuje podle vykonatelného platebního rozkazu {c:2} ze dne {d:pr} k vymožení "
            "částky {m:jist} s příslušenstvím.")
        d.p("II. Provedením exekuce se pověřuje {n:exe:1:t}, {eu:1}.")
        d.p("Odůvodnění: Oprávněný podal dne {d:navrh} návrh na nařízení exekuce. Soud zkoumal splnění podmínek "
            "podle {p:§ 44 odst. 2 zákona č. 120/2001 Sb.} a vycházel ze závěrů usnesení Nejvyššího soudu sp. zn. "
            "{j:j0}. Podle údajů z evidence obyvatel pobývá {g:pov:povinný|povinná} v {a:pov:loc}; "
            "{g:pov:jeho manželka|její manžel} {n:man:1:i} bydlí na téže adrese.")
        d.p("Poučení: Proti výroku I. lze podat odvolání do 15 dnů ode dne doručení k {k:3} prostřednictvím soudu "
            "podepsaného.")
        d.p("Dne {d:pover}", a="l")
        d.p("{g:sou:Soudce|Soudkyně}: {n:sou:1:ts}", a="r")


def doc_vyrozumeni(x, d):
    exe_hdr(x, d)
    if not x.T:
        d.p("Č. j.: {v:sz}-18", a="r")
        d.p("{n:pov:1}\n{a:pov:ml}", a="l")
        d.title("VYROZUMĚNÍ O ZAHÁJENÍ EXEKUCE")
        d.p("{g:exe:Soudní exekutor|Soudní exekutorka} {n:exe:1:t}, {eu:1}, Vás vyrozumívá, že na základě pověření "
            "{c:2} ze dne {d:pover}, č. j. {v:szexe}-8, bylo zahájeno exekuční řízení proti Vám jako "
            "{g:pov:povinnému|povinné} k vymožení pohledávky oprávněného {o:opr:2}.")
        d.t([["Vymáhaná povinnost", "Částka"], ["Jistina", "{m:jist}"], ["Náklady nalézacího řízení", "{m:nalez}"],
             ["Náklady oprávněného", "{m:nop}"], ["Zálohově náklady exekuce", "{m:nex}"]])
        d.p("Poučení:", b=True)
        d.p("Do 30 dnů ode dne doručení tohoto vyrozumění můžete podat návrh na zastavení exekuce. Vymáhanou "
            "povinnost lze uhradit na účet exekutora č. {ucet:exe:0}, variabilní symbol {v:vs}. Podle "
            "{p:§ 44a odst. 1 exekučního řádu} nesmíte od doručení vyrozumění nakládat se svým majetkem.")
        d.p("Dotazy zodpoví {n:kan:1:t}, tel. {tel:kan:3}, e-mail {mail:kan}.")
        d.p("Na vědomí: {n:man:3}, {a:man:l}", a="l")
        d.p("Dne {d:vyrozum}", a="l")
    else:
        d.p("Spisová značka: {v:sz}", a="r")
        d.p("Adresát: {n:pov:1:t}, {a:pov:l}", a="l")
        d.title("Vyrozumění o zahájení exekučního řízení a výzva k součinnosti", 12)
        d.p("Tímto Vám oznamujeme, že pod uvedenou spisovou značkou je vedena exekuce na základě pověření, které "
            "vydal {c:1} dne {d:pover}. Oprávněnou osobou je {o:opr:1}, kterou zastupuje {n:adv:1:t}.")
        d.p("Až do zaplacení dluhu je Vám zakázáno nakládat s majetkem ({p:§ 44a odst. 1 zákona č. 120/2001 Sb.}). "
            "Podle sdělení {g:pov:Vaší manželky|Vašeho manžela} {n:man:2} pobýváte převážně v {a:pov:loc}; žádáme "
            "o sdělení aktuální adresy pro doručování.")
        d.t([["Položka", "Výše"], ["dlužná jistina", "{m:jist}"], ["náklady soudního řízení", "{m:nalez}"],
             ["náklady exekuce (záloha)", "{m:nex}"]])
        d.p("Platbu lze poukázat na účet {ucet:exe:0}, VS {v:vs}. Dotazy: {n:kan:1:ts}, {tel:kan:1}.")
        d.p("Vyhotoveno dne {d:vyrozum}", a="l")
    exe_sig(x, d)


def doc_vyzva(x, d):
    exe_hdr(x, d)
    rows = [["Položka", "Částka"], ["Jistina", "{m:jist}"], ["Úrok z prodlení", "{m:urok}"],
            ["Náklady nalézacího řízení", "{m:nalez}"], ["Náklady oprávněného", "{m:nop}"],
            ["Náklady exekuce", "{m:nex}"], ["Již uhrazeno", "{m:uhrada}"], ["Sraženo ze mzdy", "{m:srazka}"],
            ["Celkem k úhradě", "{m:celkem}"]]
    if not x.T:
        d.p("Č. j.: {v:sz}-21", a="r")
        d.p("Dne {d:vyzva}", a="r")
        d.p("{n:pov:1:t}\n{a:pov:ml}", a="l")
        d.title("VÝZVA KE SPLNĚNÍ VYMÁHANÉ POVINNOSTI")
        d.p("{g:pov:Vážený pane|Vážená paní} {n:pov:5:s},", a="l")
        d.p("{g:exe:soudní exekutor|soudní exekutorka}, {g:exe:pověřený|pověřená} provedením exekuce {c:7} pod "
            "č. j. {v:szexe}-8, Vás v souladu s {p:§ 46 odst. 6 zákona č. 120/2001 Sb.} vyzývá, abyste do 15 dnů "
            "od doručení této výzvy uhradil{g:pov:|a} vymáhanou povinnost včetně zálohy na náklady exekuce.")
        d.p("Platbu proveďte na účet č. {ucet:exe:0}, IBAN {iban:exe:0}, variabilní symbol {v:vs}.")
        d.t(rows)
        d.p("Uhradíte-li vymáhanou povinnost v uvedené lhůtě, náleží exekutorovi snížená odměna podle "
            "{p:§ 6 odst. 3 vyhlášky č. 330/2001 Sb.} Neuhradíte-li ji, bude exekuce provedena i prodejem nemovitých "
            "věcí – upozorňujeme, že i {w:malý} byt ve Vašem vlastnictví může být předmětem dražby.")
        d.p("Kontaktní osoba: {n:kan:1:t}, tel. {tel:kan:0}", a="l")
    else:
        d.p("Věc: výzva k úhradě – sp. zn. {v:sz}", a="l", b=True)
        d.p("Adresát: {n:pov:1:c}, {a:pov:l}", a="l")
        d.p("Dobrý den, {g:pov:pane|paní} {n:pov:5:s},", a="l")
        d.p("jako {g:exe:soudní exekutor|soudní exekutorka} {g:exe:pověřený|pověřená} vedením exekuce na základě "
            "pověření {c:2} Vás vyzývám k úhradě dluhu ve lhůtě 15 dnů (srov. {p:§ 46 odst. 6 exekučního řádu}). "
            "Částku můžete poukázat na účet {iban:exe:0:ns} nebo uhradit v hotovosti v sídle úřadu {a:exe:l}.")
        d.t(rows[1:])
        d.p("Při neuhrazení přistoupí exekutor k soupisu movitých věcí v místě Vašeho bydliště; postižen může být "
            "i {w:malý} byt, chata či garáž. Výši odměny upravuje {p:vyhláška č. 330/2001 Sb.}")
        d.p("Datum: {d:vyzva}", a="l")
    exe_sig(x, d)


def doc_banka(x, d):
    if not x.T:
        d.p("{v:bank}", b=True, a="l")
        d.p("Oddělení exekucí a insolvencí", a="l")
        d.p("{eu:1}\n{n:exe:1:t}\n{a:exe:ml}", a="l")
        d.p("Váš dopis č. j.: {v:sz}-25 ze dne {d:dotaz}", a="l")
        d.p("Datum: {d:odpb}", a="l")
        d.title("Sdělení banky k žádosti soudního exekutora", 12)
        d.p("K Vaší žádosti o součinnost podle {p:§ 33 odst. 1 zákona č. 120/2001 Sb.} sdělujeme, že "
            "{g:pov:klient|klientka} {n:pov:1:t}, r. č. {rc:pov:ns}, nar. {nar:pov:1}, je majitelem těchto účtů:")
        d.t([["Číslo účtu", "IBAN", "Zůstatek", "Disponent"],
             ["{ucet:pov:0}", "{iban:pov:0}", "{m:zust0}", "{n:man:1:i}"],
             ["{ucet:pov:2}", "{iban:pov:2:ns}", "{m:zust1}", "—"]])
        d.p("Adresa evidovaná bankou: {a:pov:l}. Kontaktní telefon: {tel:pov:1}, e-mail: {mail:pov}. Totožnost "
            "ověřena dokladem: {idd:pov}.")
        d.p("Na účtech byly zablokovány prostředky do výše vymáhané pohledávky podle exekučního příkazu {eu:2} "
            "č. j. {v:sz}-30.")
        d.p("Vyřizuje: {n:refb:1:r}, tel. {tel:refb:2}", a="l")
        d.p("S pozdravem\n{n:refb:1:t}\nspecialista vymáhání", a="r")
    else:
        d.p("{v:bank}, centrála – Exekuce", a="l", b=True)
        d.p("Odpověď na dotaz č. j. {v:sz}-25", a="l")
        d.p("{g:exe:Vážený pane exekutore|Vážená paní exekutorko},", a="l")
        d.p("na základě Vaší žádosti ze dne {d:dotaz} sdělujeme údaje o {g:pov:klientovi|klientce}:")
        d.t([["Jméno a příjmení", "{n:pov:1:c}"], ["Rodné číslo", "{rc:pov}"], ["Datum narození", "{nar:pov:2}"],
             ["Trvalé bydliště", "{a:pov:ml}"], ["Mobilní telefon", "{tel:pov:0}"], ["Doklad totožnosti",
                                                                                   "{idd:pov}"]], head=False)
        d.t([["Produkt", "Číslo účtu", "IBAN", "Zůstatek", "Oprávněné osoby"],
             ["běžný účet", "{ucet:pov:0}", "{iban:pov:0}", "{m:zust0}", "{n:pov:1:sf}; {n:man:1:sf}"],
             ["spořicí účet", "{ucet:pov:2}", "{iban:pov:2}", "{m:zust1}", "{n:pov:1:sf}"]])
        d.p("{g:pov:Klient|Klientka} je dále {g:pov:evidován|evidována} jako zástupce právnické osoby {f:fpov}, "
            "IČO {ico:fpov}, DIČ {dic:fpov}, účet č. {ucet:fpov:0}.")
        d.p("Za banku vyřizuje {n:refb:1}, oddělení součinnosti, tel. {tel:refb:3}, e-mail {mail:refb}.")
        d.p("Datum vyhotovení: {d:odpb:1}", a="l")


def doc_cssz(x, d):
    if not x.T:
        d.p("{p:Česká správa sociálního zabezpečení}", b=True, a="l")
        d.p("{ossz}", a="l")
        d.p("Adresát: {eu:1}, {a:exe:l}", a="l")
        d.p("Naše značka: {v:vs}\nDatum: {d:odpc}", a="r")
        d.title("Sdělení údajů z evidence pojištěnců", 12)
        d.p("K Vašemu dotazu ve věci sp. zn. {v:sz} sdělujeme, že {g:pov:pojištěnec|pojištěnka} {n:pov:1:c}, rodné "
            "číslo {rc:pov}, datum narození {nar:pov:0}, adresa {a:pov:l}, je ke dni dotazu {g:pov:veden|vedena} "
            "v registru pojištěnců.")
        d.p("Plátce pojistného (zaměstnavatel): {f:zam}, IČO {ico:zam}, sídlo {a:zam:l}, ID DS {ds:zam}. "
            "Pojištění trvá od {d:orfunkce}. {g:pov:Pojištěnec|Pojištěnka} je současně {g:pov:registrován|registrována} "
            "jako OSVČ pod DIČ {dic:pov}.")
        d.p("{g:pov:Pojištěnec|Pojištěnka} není {g:pov:poživatelem|poživatelkou} důchodu a nečerpá dávky "
            "nemocenského pojištění. Údaje poskytujeme podle {p:§ 33 odst. 1 exekučního řádu}.")
        d.p("Vyřizuje: {n:refc:1:t}, tel. {tel:refc:3}, e-mail: {mail:refc}", a="l")
        d.p("{n:refc:1:ts}\nreferentka", a="r")
    else:
        d.p("{ossz}", b=True, a="l")
        d.p("pracoviště pro součinnost s exekutory", a="l")
        d.title("Odpověď na žádost o součinnost", 12)
        d.t([["Žadatel:", "{n:exe:1:t}, {eu:1}"], ["Sp. zn.:", "{v:sz}"], ["Pojištěnec:", "{n:pov:1:sf}"],
             ["Rodné číslo:", "{rc:pov:ns}"], ["Datum narození:", "{nar:pov:1}"], ["Trvalý pobyt:", "{a:pov:ml}"], ["Doklad:", "{idd:pov}"], ["DIČ OSVČ:", "{dic:pov}"],
             ["Zaměstnavatel:", "{f:zam}\nIČ {ico:zam}\n{a:zam:ml}"],
             ["Kontaktní osoba zaměstnavatele:", "{n:uct:1}, mzdová účtárna, {tel:uct:2}"]], head=False)
        d.p("Další údaje: {g:pov:pojištěnec|pojištěnka} nepobírá důchod. Evidenci nemocenského pojištění vede "
            "{p:Česká správa sociálního zabezpečení} prostřednictvím okresní správy.")
        d.p("Vyřídila: {n:refc:1:r}, dne {d:odpc}", a="l")


def doc_vozidla(x, d):
    c0, c1 = x.cars
    x.v["car0"], x.v["car1"] = "%s %s" % (c0.brand, c0.model), "%s %s" % (c1.brand, c1.model)
    x.v["car0y"], x.v["car1y"] = str(c0.year), str(c1.year)
    if not x.T:
        d.p("Odbor dopravně správních agend – registr silničních vozidel", b=True, a="l")
        d.p("Adresát: {n:exe:1:t}, {eu:1}", a="l")
        d.title("Výpis z registru silničních vozidel", 12)
        d.p("Na základě žádosti č. j. {v:sz}-27 ze dne {d:dotaz} sdělujeme, že na osobu {n:pov:1:C}, nar. "
            "{nar:pov:1}, r. č. {rc:pov}, {idd:pov}, bytem {a:pov:l}, jsou v registru evidována tato vozidla:")
        d.t([["RZ", "VIN", "Tovární značka, typ", "Rok výroby", "Vztah k vozidlu"],
             ["{spz:0}", "{vin:0}", "{v:car0}", "{v:car0y}", "vlastník a provozovatel"],
             ["{spz:1:ns}", "{vin:1}", "{v:car1}", "{v:car1y}", "vlastník; provozovatel {n:man:1:sf}"]])
        d.p("Poznámka: {w:černý} automobil RZ {spz:0} je od {d:ep} evidován se zákazem zápisu změny vlastníka.")
        d.p("Údaje jsou platné ke dni {d:odpv}.")
        d.p("Vyřizuje: {n:refv:1}, tel. {tel:refv:0}", a="l")
    else:
        d.p("Centrální registr vozidel – výpis údajů", b=True, a="l")
        d.p("Žadatel: {eu:1}, sp. zn. {v:sz}", a="l")
        d.t([["Údaj", "Hodnota"], ["Vlastník", "{n:pov:1:t}"], ["Datum narození", "{nar:pov:2}"],
             ["Adresa", "{a:pov:l}"], ["Registrační značka", "{spz:0:ns}"],
             ["Identifikační číslo vozidla (VIN)", "{vin:0}"], ["Druh, typ", "osobní automobil {v:car0}"],
             ["Rok výroby", "{v:car0y}"], ["Barva", "černá metalíza"]])
        d.p("Druhé evidované vozidlo: RZ {spz:1}, VIN {vin:1}, {v:car1}; provozovatel {n:man:1:r}, bytem v "
            "{a:man:loc}.")
        d.p("Na fotografii z technické kontroly je zachycen {w:černý} automobil s RZ {spz:0}.")
        d.p("Výpis vyhotovil{g:refv:|a}: {n:refv:1:i}, dne {d:odpv}", a="l")


def doc_kn(x, d):
    x.v["vymera"] = str(x.rng.randint(180, 1400))
    if not x.T:
        d.title("VÝPIS Z KATASTRU NEMOVITOSTÍ", 13)
        d.p("prokazující stav evidovaný k datu {d:kn} 07:00", a="c")
        d.p("Katastrální území: {a:pov:city}\nList vlastnictví: {v:lv}", a="l")
        d.p("A  Vlastník, jiný oprávněný", b=True, a="l")
        d.t([["Vlastnické právo", "Identifikátor", "Podíl"],
             ["SJM {n:pov:1:sf} a {n:man:1:sf}\n{a:pov:l}", "{rc:pov}\n{rc:man}", ""]])
        d.p("B  Nemovitosti", b=True, a="l")
        d.t([["Parcela", "Výměra [m2]", "Druh pozemku"], ["{v:parc}", "{v:vymera}", "zastavěná plocha a nádvoří"],
             ["Součástí je stavba: {a:pov:lv}, rod. dům", "", ""]])
        d.p("C  Omezení vlastnického práva", b=True, a="l")
        d.p("Exekuční příkaz k prodeji nemovitých věcí, {eu:1}, {n:exe:1:t}, č. j. {v:sz}-45 ze dne {d:ep}. "
            "Oprávnění pro: {o:opr:1}, {oid:opr}. Povinnost k: parcela {v:parc}.")
        d.p("D  Nabývací tituly", b=True, a="l")
        d.p("Kupní smlouva ze dne {d:orvznik}. Pro: {n:pov:1:sf}, RČ/IČO: {rc:pov}")
        d.p("Nemovitosti jsou v územním obvodu, ve kterém vykonává státní správu katastru nemovitostí ČR:\n"
            "{ku:1}, {kp:1}", a="l")
        d.p("Vyhotoveno: {d:kn} 07:15", a="l")
    else:
        d.title("Informace o pozemku – výpis z listu vlastnictví č. {v:lv}", 12)
        d.p("Katastrální území: {a:pov:city}; stav ke dni {d:kn}", a="l")
        d.p("Vlastníci:", b=True, a="l")
        d.p("{n:pov:1:c}, {a:pov:ml}, podíl 1/2", a="l")
        d.p("{n:man:1:c}, {a:man:l}, podíl 1/2", a="l")
        d.t([["Parcelní číslo", "Výměra", "Druh"], ["{v:parc}", "{v:vymera} m2", "zahrada"],
             ["stavba {a:pov:lv}", "", "objekt k bydlení"]])
        d.p("Omezení: exekuční příkaz {eu:2} ({n:exe:1:ts}) ze dne {d:ep}, sp. zn. {v:sz}, ve prospěch "
            "{o:opr:2}.")
        d.p("Katastrální úřad: {ku:1}\nPracoviště: {kp:1}", a="l")


def doc_ep(x, d):
    exe_hdr(x, d)
    sub = x.v["sub"]
    titles = {"ucet": "k provedení exekuce přikázáním pohledávky z účtu u peněžního ústavu",
              "mzda": "k provedení exekuce srážkami ze mzdy a jiných příjmů",
              "movite": "k provedení exekuce prodejem movitých věcí"}
    if not x.T:
        d.p("Č. j.: {v:sz}-30", a="r")
        d.title("EXEKUČNÍ PŘÍKAZ")
        d.p(titles[sub], a="c", b=True)
        d.p("{g:exe:Soudní exekutor|Soudní exekutorka} {n:exe:1:t}, {eu:1}, {g:exe:pověřený|pověřená} provedením "
            "exekuce na základě pověření {c:2} ze dne {d:pover}, č. j. {v:szexe}-8, proti "
            "{g:pov:povinnému|povinné}: {n:pov:3}, nar. {nar:pov:0}, r. č. {rc:pov}, {idd:pov}, bytem {a:pov:l}, k uspokojení "
            "pohledávky oprávněného: {o:opr:2}, {oid:opr}, ve výši {m:jist} s příslušenstvím, rozhodl{g:exe:|a} "
            "takto:")
        if sub == "ucet":
            d.p("I. Exekuce se provede přikázáním pohledávky z účtu {g:pov:povinného|povinné} č. {ucet:pov:0}, IBAN "
                "{iban:pov:0:ns}, vedeného u {v:bank}, a to až do výše {m:celkem}, podle {p:§ 303 o.s.ř.} a násl.")
            d.p("II. Peněžní ústav nesmí ode dne doručení tohoto exekučního příkazu vyplatit povinnému peněžní "
                "prostředky z účtu, s výjimkou výplaty podle {p:§ 304b o.s.ř.}")
            d.p("III. {g:pov:Povinnému|Povinné} {n:pov:3:s} se zakazuje, aby se svou pohledávkou z účtu jakkoli "
                "nakládal{g:pov:|a}.")
        elif sub == "mzda":
            d.p("I. Exekuce se provede srážkami ze mzdy a jiných příjmů {g:pov:povinného|povinné} {n:pov:2:s} podle "
                "{p:§ 276 odst. 1 o.s.ř.}")
            d.p("II. Plátci mzdy {f:zam}, IČO {ico:zam}, se sídlem {a:zam:l}, se přikazuje, aby z měsíční mzdy "
                "{g:pov:povinného|povinné} prováděl srážky a vyplácel je na účet exekutora č. {ucet:exe:0}, VS "
                "{v:vs}. Nezabavitelná částka činí {m:nezab}; čistá mzda podle sdělení plátce činí {m:mzda}.")
            d.p("III. Exekuční příkaz se doručuje k rukám mzdové účetní {n:uct:2}, tel. {tel:uct:1}.")
        else:
            d.p("I. Exekuce se provede prodejem movitých věcí {g:pov:povinného|povinné}, které se nacházejí v bytě "
                "na adrese {a:pov:l}, případně kdekoli jinde, podle {p:§ 321 o.s.ř.} a násl.")
            d.p("II. Soupis movitých věcí:")
            d.t([["Pol.", "Popis věci", "Odhadní cena"],
                 ["1", "osobní automobil {v:car0}, RZ {spz:0}, VIN {vin:0}, {w:černý} automobil s tažným zařízením",
                  "{m:auto}"], ["2", "televizor LED 140 cm", "{m:tv}"],
                 ["3", "vycpaná {w:liška} (preparát) na dřevěném podstavci", "{m:liska}"]])
            d.p("III. Soupisu byl{g:man:|a} {g:man:přítomen|přítomna} {g:man:manžel|manželka} "
                "{g:pov:povinného|povinné} {n:man:1}. Povinnému se zakazuje sepsané věci zcizit "
                "({p:§ 326 odst. 1 o.s.ř.}).")
        d.p("Poučení: Proti exekučnímu příkazu není opravný prostředek přípustný.")
        d.p("Dne {d:ep}", a="l")
    else:
        d.p("Sp. zn.: {v:sz}", a="r")
        d.title("Exekuční příkaz – " + titles[sub].replace("k provedení exekuce ", ""), 12)
        d.p("{g:exe:Pověřený soudní exekutor|Pověřená soudní exekutorka} {n:exe:1:ts} vydává v exekuční věci "
            "oprávněného {o:opr:2} proti {g:pov:povinnému|povinné} {n:pov:3:t} ({oid:pov}, {idd:pov}) tento exekuční příkaz:")
        if sub == "ucet":
            d.p("1. Postihují se pohledávky {g:pov:povinného|povinné} z účtu {ucet:pov:0} u {v:bank} a z účtu "
                "{ucet:pov:1} u {v:bank2} ({p:§ 303 a násl. o.s.ř.}).")
            d.p("2. Bance se přikazuje odepsat z účtů částku až do výše {m:celkem} a poukázat ji exekutorovi.")
            d.p("3. {g:pov:Povinný|Povinná} {n:pov:1:i} nesmí s pohledávkou nakládat.")
        elif sub == "mzda":
            d.p("1. Postihuje se mzda a jiné příjmy {g:pov:povinného|povinné} {n:pov:2:c} u plátce "
                "{f:zam} ({ico:zam}), {a:zam:l} ({p:§ 276 o.s.ř.}).")
            d.p("2. Plátce mzdy odvádí srážky na účet {iban:exe:0}; při čisté mzdě {m:mzda} je nezabavitelná částka "
                "{m:nezab}.")
            d.p("3. Kontaktní osoba plátce: {n:uct:1:f}, {mail:uct}.")
        else:
            d.p("1. Postihují se movité věci v místě bydliště {g:pov:povinného|povinné} {a:pov:l} "
                "({p:§ 321 a násl. o.s.ř.}).")
            d.t([["Č.", "Sepsaná věc", "Cena"],
                 ["1", "{v:car0}, RZ {spz:0:ns}, VIN {vin:0} – {w:černý} automobil", "{m:auto}"],
                 ["2", "{w:liška} – kožešinový přehoz", "{m:liska}"], ["3", "televizor", "{m:tv}"]])
            d.p("2. Soupis proběhl za přítomnosti {n:man:2:t} a svědka {n:svd:2:f}.")
        d.p("Poučení: opravný prostředek není přípustný. Vyhotoveno dne {d:ep}.")
    exe_sig(x, d)


def doc_drazba(x, d):
    exe_hdr(x, d)
    if not x.T:
        d.p("Č. j.: {v:sz}-52", a="r")
        d.title("DRAŽEBNÍ VYHLÁŠKA")
        d.p("(elektronická dražba nemovitých věcí)", a="c")
        d.p("{g:exe:Soudní exekutor|Soudní exekutorka} {n:exe:1:t}, {eu:1}, {g:exe:pověřený|pověřená} provedením "
            "exekuce {c:7}, ve věci oprávněného {o:opr:2} proti {g:pov:povinnému|povinné} {n:pov:3}, nar. "
            "{nar:pov:2}, bytem {a:pov:l}, vydává podle {p:§ 336b o.s.ř.} tuto dražební vyhlášku:")
        d.p("I. Dražba se koná dne {d:drazba} v 10:00 hodin elektronicky prostřednictvím dražebního portálu.")
        d.p("II. Předmětem dražby je spoluvlastnický podíl {g:pov:povinného|povinné} o velikosti 1/2 na pozemku "
            "parc. č. {v:parc}, jehož součástí je stavba {a:pov:lv}, zapsáno na LV č. {v:lv} pro katastrální území "
            "{a:pov:city}, u {ku:2}, {kp:1}. Druhým spoluvlastníkem je {n:man:1}, nar. {nar:man:0}.")
        d.p("III. Výsledná cena činí {m:vc}. Nejnižší podání se stanoví ve výši dvou třetin výsledné ceny, tj. "
            "{m:np}. Jistota činí {m:jistota} a lze ji zaplatit na účet exekutora č. {ucet:exe:0}, VS {v:vs}.")
        d.p("IV. Prohlídka se koná dne {d:prohl} ve 14:00 hodin; zájemci se mohou ohlásit u {n:kan:2:t}, tel. "
            "{tel:kan:2}. {g:pov:Povinný|Povinná} v nemovitosti nebydlí, zdržuje se v {a:pov:loc}.")
        d.p("V. Oprávněný, další věřitelé a povinný mohou uplatnit námitky podle {p:§ 336f o.s.ř.}")
        d.p("Dne {d:ep}", a="l")
    else:
        d.p("Spisová značka: {v:sz}", a="r")
        d.title("Usnesení – dražební vyhláška o elektronické dražbě", 12)
        d.p("{eu:1} vydává v exekuční věci oprávněného {o:opr:2}, zastoupeného {n:adv:7:ts}, proti "
            "{g:pov:povinnému|povinné} {n:pov:3:c} ({idd:pov}) podle {p:§ 336b odst. 2 o.s.ř.} toto usnesení:")
        d.t([["Termín dražby", "{d:drazba}, zahájení 13:00"],
             ["Předmět", "pozemek {v:parc} se stavbou {a:pov:lv}, LV {v:lv}, k. ú. {a:pov:city}"],
             ["Spoluvlastník", "{n:man:1:c}"], ["Odhad (výsledná cena)", "{m:vc}"], ["Nejnižší podání", "{m:np}"],
             ["Jistota", "{m:jistota}"], ["Účet pro jistotu", "{iban:exe:0}"]])
        d.p("Nemovitosti jsou evidovány u {ku:2}. Prohlídka proběhne dne {d:prohl}; kontaktní osoba "
            "{n:kan:1}, {mail:kan}.")
        d.p("Podle místního šetření {g:pov:povinný|povinná} bydlí v {a:pov:loc} a s exekutorem nespolupracuje.")
        d.p("Vyhotoveno dne {d:ep}", a="l")
    exe_sig(x, d)


def doc_naklady(x, d):
    exe_hdr(x, d)
    rows = [["Položka", "Částka"], ["Odměna exekutora", "{m:odmena}"], ["Paušální náhrada hotových výdajů", "{m:hv}"],
            ["DPH 21 %", "{m:dph}"], ["Celkem náklady exekuce", "{m:nex}"]]
    if not x.T:
        d.p("Č. j.: {v:sz}-60", a="r")
        d.title("PŘÍKAZ K ÚHRADĚ NÁKLADŮ EXEKUCE")
        d.p("{g:exe:Soudní exekutor|Soudní exekutorka} {n:exe:1:t}, {eu:1}, ve věci oprávněného {o:opr:2}, "
            "{oid:opr}, proti {g:pov:povinnému|povinné} {n:pov:3}, nar. {nar:pov:1}, bytem {a:pov:l}, vydává "
            "podle {p:§ 88 odst. 1 zákona č. 120/2001 Sb.} tento příkaz k úhradě nákladů exekuce:")
        d.p("I. Náklady exekuce se určují takto:")
        d.t(rows)
        d.p("II. Náklady oprávněného se určují částkou {m:nop}; vznikly zastoupením {n:adv:7:t}.")
        d.p("III. {g:pov:Povinný|Povinná} {n:pov:1:s} je {g:pov:povinen|povinna} uhradit náklady exekuce a náklady "
            "oprávněného na účet exekutora č. {ucet:exe:0}.")
        d.p("Odůvodnění: Výše odměny byla stanovena podle {p:§ 6 odst. 1 vyhlášky č. 330/2001 Sb.}, náhrada "
            "hotových výdajů podle {p:§ 13 odst. 1 vyhlášky č. 330/2001 Sb.} K tomu srov. nález Ústavního soudu "
            "sp. zn. {j:us}.")
        d.p("Poučení: Proti tomuto příkazu lze podat námitky do 8 dnů ode dne doručení "
            "({p:§ 88 odst. 3 exekučního řádu}).")
        d.p("Dne {d:naklady}", a="l")
        d.p("Doručuje se: {n:pov:3:t}; {n:adv:3:t}; {n:man:3:i}", a="l")
    else:
        d.p("Sp. zn.: {v:sz}", a="r")
        d.title("Příkaz k úhradě nákladů exekuce", 13)
        d.p("V exekuční věci oprávněného {o:opr:2} proti {g:pov:povinné osobě|povinné osobě} {n:pov:3:c}, "
            "r. č. {rc:pov}, {a:pov:ml}\nse podle {p:§ 88 exekučního řádu} ukládá povinnému zaplatit:")
        d.t(rows[1:])
        d.p("Náklady oprávněného (zastoupení {n:adv:7:ts}) činí {m:nop}. Splatnost do 15 dnů na účet "
            "{iban:exe:0:ns}.")
        d.p("Odměna vychází z {p:vyhlášky č. 330/2001 Sb.}; srov. též usnesení sp. zn. {j:j1}.")
        d.p("Námitky lze podat do 8 dnů. Vydáno dne {d:naklady}.")
    exe_sig(x, d)


def doc_email(x, d_unused=None):
    when = datetime.combine(x.dates["mail2"], datetime.min.time()).replace(
        hour=10 + x.i, minute=15, tzinfo=timezone(timedelta(hours=1)))
    m = Mail(x, when)
    b = m.body
    if not x.T:
        m.addr("From", "{n:pov:1}", "pov")
        m.addr("To", "{eu:1}", "exe")
        m.addr("Cc", "{n:man:1}", "man")
        m.subject("Re: Exekuce {v:sz} – {g:pov:povinný|povinná} {n:pov:1:s}")
        b.p("Dobrý den, {g:kan:pane|paní} {n:kan:5:s},")
        b.p("děkuji za odpověď. Momentálně bydlím v {a:pov:loc}, poštu si ale vyzvedávám na adrese {a:pov:l}. "
            "Navrhuji splátky ve výši {m:splatka} měsíčně, první splátku jsem poslal{g:pov:|a} dne {d:uhrada} z "
            "účtu {ucet:pov:1}.")
        b.p("Jednání u soudu nemělo zrovna {w:veselý} průběh, ale chci to vyřešit. V podnikání jsem byl{g:pov:|a} "
            "{w:novák} a podcenil{g:pov:|a} jsem to. Jsem k zastižení na čísle {tel:pov:3}.")
        b.p("S pozdravem\n{n:pov:1}")
        b.p("Dne {d:mail1} v 9:12 {n:kan:1:t} <{mail:kan}> napsal{g:kan:|a}:")
        b.p("{g:pov:Vážený pane|Vážená paní} {n:pov:5:s},", q=True)
        b.p("sdělujeme Vám, že dluh vůči oprávněnému {o:opr:3} činí celkem {m:celkem}. Splátkový kalendář je možný "
            "pouze se souhlasem oprávněného a jeho zástupce {n:adv:2:t}.", q=True)
        b.p("{n:kan:1:t}\n{g:kan:exekutorský kandidát|exekutorská kandidátka}\n{eu:1}, tel. {tel:kan:0}", q=True)
        if x.i % 2 == 0:
            a = Doc(x)
            a.p("Návrh splátkového kalendáře – {g:pov:povinný|povinná} {n:pov:1:c}, nar. {nar:pov:1}")
            a.p("Sp. zn. {v:sz}, oprávněný {o:opr:1}")
            a.p("Měsíční splátka {m:splatka}, splatná vždy k 15. dni v měsíci, z účtu {iban:pov:1}.")
            a.p("Ručitel: {n:svd:1}, r. č. {rc:svd:ns}, {a:svd:l}")
            m.atts.append(("splatkovy_kalendar.txt", "txt", a))
        else:
            a = Doc(x)
            a.title("Potvrzení o výši příjmu", 12)
            a.p("Zaměstnavatel {f:zam}, IČO {ico:zam}, se sídlem {a:zam:l}, potvrzuje, že {g:pov:pan|paní} "
                "{n:pov:1:t}, nar. {nar:pov:0}, bytem {a:pov:l}, je u nás {g:pov:zaměstnán|zaměstnána} a {g:pov:jeho|její} "
                "průměrný čistý měsíční příjem činí {m:mzda}.")
            a.p("Vyřizuje: {n:uct:1}, tel. {tel:uct:3}, e-mail {mail:uct}", a="l")
            m.atts.append(("potvrzeni_prijmu.pdf", "pdf", a))
    else:
        m.addr("From", "{n:adv:1:t}", "adv")
        m.addr("To", "{n:kan:1:t}", "kan")
        m.addr("Cc", "{o:opr:1}", "opr")
        m.subject("Fwd: {v:sz} – návrh splátek, {n:pov:1:c}")
        b.p("{g:kan:Vážený pane kolego|Vážená paní kolegyně},")
        b.p("přeposílám zprávu {g:pov:povinného|povinné} {n:pov:2:i}, která dorazila do naší kanceláře. "
            "{g:pov:Povinný|Povinná} uvádí kontakt {tel:pov:2} a e-mail {mail:pov}; podle všeho pobývá v "
            "{a:pov:loc}. Můj kolega je v exekuční agendě {w:novák}, proto věc vyřizuji osobně.")
        b.p("Klient souhlasí se splátkami ve výši {m:splatka}, pokud první z nich bude uhrazena do {d:uhrada2}.")
        b.p("S pozdravem\n{n:adv:1:t}\n{g:adv:advokát|advokátka}, {a:adv:l}\ntel. {tel:adv:1}")
        b.p("---------- Přeposlaná zpráva ----------\nOd: {n:pov:1} <{mail:pov}>\nDatum: {d:mail1}", q=True)
        b.p("Dobrý den, posílám návrh splátek. Na posledním jednání byl {w:veselý} průběh jen do chvíle, kdy padla "
            "řeč na úroky. Platit budu z účtu {iban:pov:1:ns}. {n:pov:1:f}, {a:pov:l}", q=True)
        if x.i % 2 == 1:
            a = Doc(x)
            a.p("SPLÁTKOVÝ KALENDÁŘ (návrh)")
            a.p("Dlužník: {n:pov:1:sf}, datum narození {nar:pov:0}, {idd:pov}")
            a.p("Věřitel: {o:opr:1}, zastoupený {n:adv:7:ts}")
            a.p("Splátka {m:splatka} měsíčně na účet zástupce věřitele; telefon dlužníka {tel:pov:1}.")
            m.atts.append(("splatky_navrh.txt", "txt", a))
        else:
            a = Doc(x)
            a.title("Čestné prohlášení o majetkových poměrech", 12)
            a.p("Já, {n:pov:1:t}, r. č. {rc:pov}, bytem {a:pov:l}, prohlašuji, že vlastním osobní automobil RZ "
                "{spz:0} a že jsem {g:pov:zaměstnán|zaměstnána} u společnosti {f:zam} s čistým příjmem {m:mzda}.")
            a.p("Domácnost sdílím s {n:man:7}, nar. {nar:man:2}.")
            a.p("Datum: {d:mail1}", a="l")
            m.atts.append(("prohlaseni.pdf", "pdf", a))
    return m


def doc_rozpis(x, d):
    m = x.money
    n = lambda k, s=1: Num(s * m[k] / 100)
    if not x.T:
        d.sheet("Rozpis")
        d.p("Rozpis pohledávky ke dni {d:rozpis}", b=True)
        d.t([["Oprávněný:", "{o:opr:1}"], ["Povinný:", "{n:pov:1:c}", "nar. {nar:pov:1}"],
             ["Spisová značka:", "{v:sz}"]], head=False)
        d.t([["Položka", "Období od", "Období do", "Částka (Kč)", "Poznámka"],
             ["Jistina", "", "", n("jist"), "smlouva ze dne {d:smlouva:1}"],
             ["Úrok z prodlení 8,75 % p.a.", "{d:splat1:1}", "{d:rozpis:1}", n("urok"), ""],
             ["Náklady nalézacího řízení", "", "", n("nalez"), "{c:1}, č. j. {v:szc}-12"],
             ["Náklady oprávněného", "", "", n("nop"), "zastoupení {n:adv:7:ts}"],
             ["Náklady exekuce", "", "", n("nex"), "{eu:1}"],
             ["Úhrada povinného", "{d:uhrada:1}", "", n("uhrada", -1), "platba z účtu {ucet:pov:1}"],
             ["Srážka ze mzdy", "{d:uhrada2:1}", "", n("srazka", -1), "plátce mzdy {f:zam}"],
             ["Celkem k úhradě", "", "", n("celkem"), "{m:celkem}"]])
        d.sheet("Účastníci")
        d.t([["Role", "Jméno / firma", "Nar. / IČO", "Adresa", "Kontakt"],
             ["Oprávněný", "{o:opr:1}", "{ico:opr}" if x.opr_firm else "{nar:opr:0}", "{a:opr:l}", "{tel:opr:3}"],
             ["Povinný", "{n:pov:1:sf}", "{nar:pov:0}", "{a:pov:l}", "{tel:pov:1}"],
             ["Manžel/ka", "{n:man:1:sf}", "{nar:man:0}", "{a:man:l}", "{mail:man}"],
             ["Zástupce", "{n:adv:1:t}", "", "{a:adv:l}", "{mail:adv}"],
             ["Exekutor", "{n:exe:1:t}", "", "{a:exe:l}", "{tel:exe:3}"],
             ["Plátce mzdy", "{f:zam}", "{ico:zam}", "{a:zam:l}", "{mail:zam}"]])
    else:
        d.sheet("Pohledávka")
        d.p("Přehled dluhu – sp. zn. {v:sz}", b=True)
        d.t([["Věřitel", "{o:opr:1}", "{oid:opr}"], ["Dlužník", "{n:pov:1:t}", "r. č. {rc:pov}, DIČ {dic:pov}"],
             ["Doručovací adresa", "{a:pov:l}", ""]], head=False)
        d.t([["Druh", "Datum", "Kč", "Komentář"],
             ["jistina", "{d:splat:1}", n("jist"), "{c:1}"],
             ["úroky", "{d:rozpis:1}", n("urok"), "dle {p:nařízení vlády č. 351/2013 Sb.}"],
             ["náklady řízení", "{d:pr:1}", n("nalez"), "k rukám {n:adv:2:ts}"],
             ["náklady exekuce", "{d:naklady:1}", n("nex"), ""],
             ["náklady oprávněného", "", n("nop"), ""],
             ["zaplaceno", "{d:uhrada:1}", n("uhrada", -1), "z účtu {iban:pov:1}"],
             ["srážky", "{d:uhrada2:1}", n("srazka", -1), "{f:zam}, mzdová účetní {n:uct:1:i}"],
             ["zbývá", "", n("celkem"), "{m:celkem}"]])
        d.sheet("Osoby")
        d.t([["Osoba", "Údaje", "Telefon", "E-mail"],
             ["dlužník", "{n:pov:1:c}, nar. {nar:pov:2}, {a:pov:l}", "{tel:pov:0}", "{mail:pov}"],
             ["manžel/ka", "{n:man:1}, {a:man:loc}", "{tel:man:2}", ""],
             ["exekutor", "{n:exe:1:ts}, {eu:1}", "{tel:exe:1}", "{mail:exe}"],
             ["svědek", "{n:svd:1:f}, {a:svd:l}", "{tel:svd:3}", "{mail:svd}"]])


def dorucenka(x, d):
    """Second page of some scans: a delivery slip."""
    if not x.T:
        d.title("DORUČENKA", 13)
        d.p("Adresát: {n:pov:1}\n{a:pov:ml}", a="l")
        d.p("Odesílatel: {eu:1}, {a:exe:l}", a="l")
        d.p("Č. j.: {v:sz}", a="l")
        d.p("Písemnost převzal{g:man:|a} dne {d:vyrozum}: {n:man:1:i} ({g:man:manžel|manželka} adresáta), "
            "{idd:man}", a="l")
        d.p("Podpis doručovatele: ..............................", a="l")
    else:
        d.title("Dodejka – potvrzení o doručení", 12)
        d.p("Do vlastních rukou: {n:pov:1:c}, {a:pov:l}", a="l")
        d.p("Odesílatel: {n:exe:1:t}, {eu:1}", a="l")
        d.p("Datum dodání: {d:vyzva}", a="l")
        d.p("Převzal{g:man:|a}: {g:man:manžel|manželka} {n:man:1:sf}, tel. {tel:man:1}", a="l")
        d.p("Poznámka doručovatele: adresát zastižen nebyl, údajně se zdržuje v {a:pov:loc}.", a="l")


# type, short file name, builder, formats for spis01..06
DOCS = [
    ("zaloba", "zaloba", doc_zaloba, ["docx", "pdf", "docx", "pdf", "docx", "pdf"]),
    ("plna_moc", "plna_moc", doc_plna_moc, ["scan_pdf", "tiff", "scan_pdf", "docx", "tiff", "pdf"]),
    ("platebni_rozkaz", "platebni_rozkaz", doc_platebni_rozkaz, ["pdf", "docx", "pdf", "docx", "pdf", "docx"]),
    ("vypis_or", "vypis_or", doc_vypis_or, ["tiff", "scan_pdf", "pdf", "tiff", "scan_pdf", "docx"]),
    ("usneseni_o_narizeni_exekuce", "povereni", doc_pov, ["pdf", "pdf", "docx", "pdf", "docx", "docx"]),
    ("vyrozumeni_o_zahajeni", "vyrozumeni", doc_vyrozumeni, ["docx", "pdf", "docx", "pdf", "pdf", "docx"]),
    ("vyzva_ke_splneni", "vyzva", doc_vyzva, ["docx", "docx", "pdf", "docx", "pdf", "pdf"]),
    ("lustrace_banka", "lustrace_banka", doc_banka, ["scan_pdf", "xlsx", "tiff", "pdf", "xlsx", "scan_pdf"]),
    ("lustrace_cssz", "lustrace_cssz", doc_cssz, ["tiff", "scan_pdf", "pdf", "docx", "tiff", "pdf"]),
    ("lustrace_vozidla", "lustrace_vozidla", doc_vozidla, ["pdf", "tiff", "scan_pdf", "docx", "scan_pdf", "pdf"]),
    ("vypis_kn", "vypis_kn", doc_kn, ["scan_pdf", "pdf", "tiff", "docx", "pdf", "tiff"]),
    ("exekucni_prikaz", "exekucni_prikaz", doc_ep, ["docx", "pdf", "docx", "pdf", "docx", "pdf"]),
    ("drazebni_vyhlaska", "drazebni_vyhlaska", doc_drazba, ["pdf", "docx", "scan_pdf", "pdf", "tiff", "scan_pdf"]),
    ("prikaz_k_uhrade_nakladu", "prikaz_naklady", doc_naklady, ["pdf", "docx", "pdf", "docx", "pdf", "docx"]),
    ("emailova_korespondence", "korespondence", doc_email, ["eml"] * 6),
    ("rozpis_pohledavky", "rozpis_pohledavky", doc_rozpis, ["xlsx"] * 6),
]
EXT = {"docx": "docx", "pdf": "pdf", "scan_pdf": "pdf", "tiff": "tif", "xlsx": "xlsx", "eml": "eml"}


# --------------------------------------------------------------------------- checks

def _ws(s):
    return re.sub(r"\s+", " ", s)


def docx_text(b):
    d = docx.Document(io.BytesIO(b))
    out = [p.text for p in d.sections[0].header.paragraphs] + [p.text for p in d.paragraphs]
    out += [c.text for t in d.tables for row in t.rows for c in row.cells]
    return "\n".join(out)


def xlsx_text(b):
    from lxml import etree
    z = zipfile.ZipFile(io.BytesIO(b))
    q = "{%s}" % NS_MAIN
    sst = []
    if "xl/sharedStrings.xml" in z.namelist():
        sst = ["".join(t.text or "" for t in si.iter(q + "t"))
               for si in etree.fromstring(z.read("xl/sharedStrings.xml")).iter(q + "si")]
    out = []
    for n in z.namelist():
        if n.startswith("xl/worksheets/"):
            for c in etree.fromstring(z.read(n)).iter(q + "c"):
                if c.get("t") == "s":
                    out.append(sst[int(c.find(q + "v").text)])
                elif c.get("t") == "inlineStr":
                    out.append("".join(t.text or "" for t in c.iter(q + "t")))
    return "\n".join(out)


def eml_text(b):
    msg = message_from_bytes(b, policy=email.policy.default)
    out = ["%s: %s" % (h, msg[h]) for h in ("From", "To", "Cc", "Subject") if msg[h]]
    out.append(msg.get_body(("plain",)).get_content())
    for part in msg.iter_attachments():
        out.append(pdf_text(part.get_content()) if part.get_content_type() == "application/pdf"
                   else part.get_content())
    return "\n".join(out)


def check(entry, src, extracted):
    srcn = src.replace("\n", " ")
    errs = []
    for t, n in Counter(e["text"] for e in entry["sensitive"]).items():
        if srcn.count(t) < n:
            errs.append(("text", t, srcn.count(t), n))
    parts = Counter(p for e in entry["sensitive"] for p in e["parts"])
    for p, n in parts.items():
        if src.count(p) < n:  # parts never span a line
            errs.append(("part", p, src.count(p), n))
    prot = Counter(entry["protected"])
    for p, n in prot.items():
        if srcn.count(p) != n:
            errs.append(("protected", p, srcn.count(p), n))
    if extracted is not None:
        ex = _ws(extracted)
        for p, n in list(parts.items()) + list(prot.items()):
            if ex.count(_ws(p)) < n:
                errs.append(("extracted", p, ex.count(_ws(p)), n))
    if errs:
        raise AssertionError("%s: %s" % (entry["file"], errs[:6]))


# --------------------------------------------------------------------------- main

def build(split, out):
    rng = random.Random(SEEDS[split])
    common = COMMON_SUR[:]
    rng.shuffle(common)
    shift = 3 if split == "test" else 0
    docs = []
    for i in range(6):
        case = Case(split, i, random.Random(rng.randrange(2 ** 31)), common)
        cdir = "spis%02d" % (i + 1)
        os.makedirs(os.path.join(out, cdir), exist_ok=True)
        for f in os.listdir(os.path.join(out, cdir)):
            os.remove(os.path.join(out, cdir, f))
        font = ["sans-serif", "serif"][(i + shift) % 2]
        for k, (typ, short, fn, fmts) in enumerate(DOCS):
            fmt = fmts[(i + shift) % 6]
            name = "%02d_%s" % (k + 1, short)
            if typ == "exekucni_prikaz":
                name += "_" + case.v["sub"]
            rel = "%s/%s.%s" % (cdir, name, EXT[fmt])
            drng = random.Random("%s-%s" % (SEEDS[split], rel))
            if typ == "emailova_korespondence":
                d = fn(case)
                data = to_eml(d, "%s.%s.%d" % (split, cdir, k), case.T, font)
                extracted = eml_text(data)
            else:
                d = Doc(case)
                fn(case, d)
                if fmt == "docx":
                    data = to_docx(d, ["Calibri", "Cambria"][(i + shift) % 2])
                    extracted = docx_text(data)
                elif fmt == "xlsx":
                    data = to_xlsx(d, shared=(i + shift) % 2 == 0)
                    extracted = xlsx_text(data)
                else:
                    if fmt in ("scan_pdf", "tiff") and (i + k) % 3 == 0:
                        d.nxt = Doc(case)
                        dorucenka(case, d.nxt)
                    pdf = html_to_pdf(to_html(d), font)
                    if getattr(d, "nxt", None):
                        with fitz.open("pdf", pdf) as p1, fitz.open("pdf", html_to_pdf(to_html(d.nxt), font)) as p2:
                            p1.insert_pdf(p2)
                            pdf_meta(p1)
                            pdf = p1.tobytes(garbage=4, deflate=True, no_new_id=True)
                    extracted = pdf_text(pdf)
                    if fmt == "scan_pdf":
                        data = to_scan_pdf(raster(pdf, drng, 200, True), 200)
                    elif fmt == "tiff":
                        g4 = (i + k) % 2 == 0
                        data = to_tiff(raster(pdf, drng, 300 if g4 else 200, False), 300 if g4 else 200, g4)
                    else:
                        data = pdf
            entry = {"file": rel, "case": cdir, "type": typ, "format": fmt, "sensitive": [], "protected": []}
            nxt = getattr(d, "nxt", None)
            for mk in d.marks() + (nxt.marks() if nxt else []):
                if mk.kind == "P":
                    entry["protected"].append(mk.text)
                else:
                    entry["sensitive"].append({"kind": mk.kind, "text": mk.text.replace("\n", " "),
                                               "parts": mk.parts, "person": mk.person})
            check(entry, d.text() + ("\n" + nxt.text() if nxt else ""), extracted)
            if fmt == "scan_pdf":
                assert pdf_text(data).strip() == "", rel  # scans carry no text layer
            with open(os.path.join(out, rel), "wb") as fh:
                fh.write(data)
            docs.append(entry)
    man = {"split": split, "seed": SEEDS[split], "documents": docs}
    with open(os.path.join(out, "manifest.json"), "w", encoding="utf-8", newline="\n") as fh:
        json.dump(man, fh, ensure_ascii=False, indent=1)
        fh.write("\n")
    return man


def main(argv=None):
    ap = argparse.ArgumentParser(description="Generate the synthetic Czech evaluation corpus.")
    ap.add_argument("--split", choices=sorted(SEEDS), required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    man = build(a.split, a.out)
    print("%s: %d documents written to %s" % (a.split, len(man["documents"]), a.out))


if __name__ == "__main__":
    main()
