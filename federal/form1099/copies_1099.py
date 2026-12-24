"""1099s on paper: each recipient's copy on the IRS's own form, and the text alone for
printing on the IRS's red pre-printed forms.

The PDF's boxes are numbered: LEFT and RIGHT are for the December 2026 forms, which have
the same numbers on every copy.
"""
import logging
import pathlib
import re
import sys
from decimal import Decimal

from pypdf import PageObject, PdfReader, PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

import formfill
import iris
import tax_ids
from figures_1099 import TOTAL_1096, clean, shown_name, total

logging.getLogger("pypdf").setLevel(logging.ERROR)  # it remarks on every page without boxes

REVISION = "Rev. December 2026"
FILES = {"NEC": "f1099nec.pdf", "MISC": "f1099msc.pdf"}
LEFT = {"year": 1, "payer": 2, "street": 3, "suite": 4, "city": 5, "phone": 6, "state": 7, "country": 8, "zip": 9,
        "payer_tin": 10, "tin": 11, "name": 12, "to_street": 13, "to_suite": 14, "to_city": 15, "to_state": 16,
        "to_country": 17, "to_zip": 18, "account": 19}
RIGHT = {"NEC": {"1a": 20, "1d": 24, "3": 25, "4": 26, "withheld": 27, "state_no": 29, "income": 31},
         "MISC": {"1": 20, "2": 21, "3": 22, "4": 23, "5": 24, "6": 25, "8": 26, "9": 27, "10": 28, "11": 29, "12": 30,
                  "14": 34, "15": 35, "withheld": 36, "state_no": 38, "income": 40}}
FORM_1096 = {"name": 1, "street": 2, "suite": 3, "city": 4, "state": 5, "country": 6, "zip": 7, "contact": 8,
             "phone": 9, "email": 10, "ein": 12, "count": 14, "withheld": 15, "total": 16}
CHECK_1096 = {"MISC": "/22", "NEC": "/23"}
HALF = 396  # the pre-printed forms are two to a page, 5.5 inches apart


def right_revision(form: pathlib.Path, name: str) -> bool:
    return any(REVISION in t and f"1099-{name}" in t for t in (p.extract_text() or "" for p in PdfReader(form).pages[1:]))


def phone(p: dict) -> str:
    n = tax_ids.digits(p["phone"])
    return f"{n[:3]}-{n[3:6]}-{n[6:]}" if len(n) == 10 else p["phone"]


def postal(text: str) -> str:
    n = tax_ids.digits(text)
    return f"{n[:5]}-{n[5:]}" if len(n) == 9 else n


def boxes(year: int, p: dict, f: dict, for_irs: bool) -> dict:
    """What goes in each numbered box. The IRS's copy has the whole tax ID, amounts
    without commas and no marks in names; the recipient's has the last four digits."""
    v, st, at = f["vendor"], f["state"], RIGHT[f["form"]]
    tidy = (lambda s: clean(s, "-/&")) if for_irs else (lambda s: s)
    amount = (lambda x: f"{x:.2f}") if for_irs else (lambda x: f"{x:,.2f}")
    tin = (tax_ids.written if for_irs else tax_ids.masked)(v["tax_id"], v["tin_type"]) if v["tax_id"] else ""
    name = tidy(shown_name(v)) + ("\n" + tidy(v["name2"]) if v["name2"] else "")
    out = {"year": str(year), "payer": tidy(p["name"]), "street": tidy(p["address"]), "suite": tidy(p["address2"]),
           "city": tidy(p["city"]), "phone": phone(p), "state": p["state"].upper(), "country": "US",
           "zip": postal(p["zip"]), "payer_tin": tax_ids.written(p["ein"], "EIN") if p["ein"] else "", "tin": tin, "name": name,
           "to_street": tidy(v["address"]), "to_suite": tidy(v["address2"]), "to_city": tidy(v["city"]),
           "to_state": v["state"], "to_country": "US", "to_zip": postal(v["zip"]), "account": iris.account(v)}
    vals = {LEFT[k]: x for k, x in out.items()}
    vals.update({at[b]: amount(x) for b, x in f["box"].items()})
    if st:
        vals[at["state_no"]] = f"{st['state']} {st['account']}".strip()
        vals.update({at[k]: amount(st[k]) for k in ("withheld", "income") if st[k]})
    return {k: x for k, x in vals.items() if x}


def recipient(form: pathlib.Path, year: int, p: dict, f: dict, out: pathlib.Path, font: str = "courier") -> None:
    """Copy B with its instructions, and Copy 2 when there's state tax or income."""
    copies = ["CopyB"] + (["Copy2"] if f["state"] else [])
    names = {}
    for full in PdfReader(form).get_fields():
        if m := re.search(r"\.(Copy.)\[0\]\..*?f2_(\d+)\[0\]$", full):
            names[m[1], int(m[2])] = full
    try:
        vals = {names[c, n]: text for c in copies for n, text in boxes(year, p, f, False).items()}
    except KeyError as e:
        sys.exit(f"{form.name} has no box {e}: is it the {REVISION} form?")
    filled = formfill.fill(str(form), vals, font=font, flatten=True, shrink=True)
    pages = [page.extract_text() or "" for page in filled.pages]
    done = PdfWriter()
    b = next(i for i, t in enumerate(pages) if "Copy B" in t and "For Recipient" in t)
    done.add_page(filled.pages[b])
    done.add_page(filled.pages[b + 1])  # Instructions for Recipient: the back
    if f["state"]:
        done.add_page(filled.pages[next(i for i, t in enumerate(pages) if "Copy 2" in t and "state" in t)])
    formfill.save(done, str(out))


def places(form: pathlib.Path) -> tuple[dict, dict]:
    """Where the boxes are on the form's first real page: text by number, check marks by value."""
    text, marks = {}, {}
    for a in PdfReader(form).pages[1]["/Annots"].get_object():
        a = a.get_object()
        rect = [float(x) for x in a["/Rect"]] if "/Rect" in a else None
        if m := re.fullmatch(r"f1_(\d+)\[0\]", str(a.get("/T", ""))):
            text[int(m[1])] = (rect, int(a.get("/Q", 0)))
        elif "/AP" in a and "/N" in a["/AP"] and a.get("/Subtype") == "/Widget":
            for k in a["/AP"]["/N"].get_object():
                marks.setdefault(k, rect)
    return text, marks


def draw(text: str, rect: list[float], align: int, dx: float, dy: float) -> str:
    """The text in black Courier, inside its box, as PDF drawing commands."""
    lines = text.split("\n")
    size = formfill.fitted(text, rect)
    step = size * 1.15
    y = (rect[1] + rect[3]) / 2 + step * (len(lines) - 1) / 2 - size * 0.3
    out = []
    for i, line in enumerate(lines):
        wide = len(line) * size * 0.6
        x = {0: rect[0] + 2, 1: (rect[0] + rect[2] - wide) / 2, 2: rect[2] - 2 - wide}[align]
        safe = re.sub(r"([\\()])", r"\\\1", line)
        out.append(f"BT /F1 {size:g} Tf {x + dx:.2f} {y - i * step + dy:.2f} Td ({safe}) Tj ET")
    return "\n".join(out)


def page_of(commands: list[str]) -> PageObject:
    page = PageObject.create_blank_page(width=612, height=792)
    stream = DecodedStreamObject()
    stream.set_data(("0 g\n" + "\n".join(commands)).encode("cp1252", "replace"))
    font = DictionaryObject({NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"),
                             NameObject("/BaseFont"): NameObject("/Courier"),
                             NameObject("/Encoding"): NameObject("/WinAnsiEncoding")})
    page[NameObject("/Contents")] = stream
    page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})})
    return page


def preprinted(form: pathlib.Path, year: int, p: dict, forms: list[dict], out: pathlib.Path,
               nudge: tuple[float, float] = (0, 0)) -> None:
    """Copy A's text alone, two forms to a page, for the IRS's red forms. nudge: points
    right and down."""
    text, _ = places(form)
    done = PdfWriter()
    for i in range(0, len(forms), 2):
        commands = [draw(x, *text[n], nudge[0], -nudge[1] - HALF * j)
                    for j, f in enumerate(forms[i:i + 2]) for n, x in boxes(year, p, f, True).items()]
        done.add_page(page_of(commands))
    formfill.save(done, str(out))


def transmittal(form: pathlib.Path, p: dict, forms: list[dict], kind: str, out: pathlib.Path,
                nudge: tuple[float, float] = (0, 0)) -> None:
    """The Form 1096 that goes with one kind of 1099 on paper: its text alone."""
    text, marks = places(form)
    vals = {"name": clean(p["name"], "-/&"), "street": clean(p["address"], "-/&"), "suite": clean(p["address2"], "-/&"),
            "city": clean(p["city"], "-/&"), "state": p["state"].upper(), "country": "US", "zip": postal(p["zip"]),
            "contact": clean(p["contact"], "-/&"), "phone": phone(p), "email": p["email"],
            "ein": tax_ids.written(p["ein"], "EIN"), "count": str(sum(f["form"] == kind for f in forms)),
            "withheld": f"{total(forms, kind, '4'):.2f}" if total(forms, kind, "4") else "",
            "total": f"{sum((total(forms, kind, b) for b in TOTAL_1096[kind]), Decimal(0)):.2f}"}
    commands = [draw(x, *text[FORM_1096[k]], nudge[0], -nudge[1]) for k, x in vals.items() if x]
    commands.append(draw("X", marks[CHECK_1096[kind]], 1, nudge[0], -nudge[1]))
    done = PdfWriter()
    done.add_page(page_of(commands))
    formfill.save(done, str(out))
