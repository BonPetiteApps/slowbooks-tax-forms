"""The copies an employee gets, on the IRS's own W-2: Copy B (their federal return),
Copy C (theirs to keep) and Copy 2 (their state return), with the instructions the IRS
prints on the backs. Only the last four digits of the SSN are on them, which the IRS
allows for employee copies.

The PDF's boxes are numbered, and the numbers change with the year: MAP is for the
2026 form.
"""
import logging
import pathlib
import re
import sys

from pypdf import PageObject, PdfReader, PdfWriter
from pypdf.generic import DecodedStreamObject, NameObject

import efw2
import formfill

logging.getLogger("pypdf").setLevel(logging.ERROR)  # it remarks on every page without boxes

COPIES = ("CopyB", "CopyC", "Copy2")
CHECKS = {"statutory": "c2_2", "retirement": "c2_3", "sick_pay": "c2_4"}
MAP = {"ssn": 1, "ein": 2, "employer": 3, "first": 5, "last": 6, "suffix": 7, "address": 8,
       **{str(b): 8 + b for b in range(1, 9)}, "10": 18, "11": 19,
       "12": ((20, 21), (22, 23), (24, 25), (26, 27)), "14a": 28, "14b": (29, 30),
       "states": ((31, 32, 35, 37), (33, 34, 36, 38)), "local": ((39, 41, 43), (40, 42, 44))}
YEARS = {2026}


def form_year(form: pathlib.Path) -> int | None:
    """The year printed on Copy B."""
    for page in PdfReader(form).pages:
        t = page.extract_text() or ""
        if "To Be Filed With Employee" in t and "FEDERAL" in t:
            years = set(re.findall(r"\b20\d\d\b", t))
            return int(years.pop()) if len(years) == 1 else None
    return None


def place(p: dict) -> str:
    return "\n".join(filter(None, (p["address"], p["address2"], f"{p['city']} {p['state']} {p['zip']}")))


def shown(v) -> str:
    return f"{v:,.2f}" if v else ""


def sheets(c: dict, e: dict) -> list[dict]:
    """What goes in each numbered box, a form at a time: past four box 12 codes, two
    states or two localities the rest goes on another W-2, without the federal boxes."""
    codes = [(k[2:], v) for k, v in e["box"].items() if k.startswith("12") and v]
    codes.sort(key=lambda x: (len(x[0]), x[0]))
    ein = efw2.digits(c["ein"])
    out = []
    while not out or codes or len(out) * 2 < max(len(e["states"]), len(e["local"])):
        n = len(out) * 2
        v = {MAP["ssn"]: f"XXX-XX-{e['last4']}" if e["last4"] else "", MAP["ein"]: f"{ein[:2]}-{ein[2:]}" if ein else "",
             MAP["employer"]: c["name"] + "\n" + place(c), MAP["first"]: f"{e['first']} {e['middle']}".strip(),
             MAP["last"]: e["last"], MAP["suffix"]: e["suffix"], MAP["address"]: place(e)}
        if not out:
            v.update({MAP[k]: shown(e["box"].get(k)) for k in ("1", "2", "3", "4", "5", "6", "7", "8", "10")})
            v[MAP["11"]] = shown(e["box"].get("11", 0) + e["box"].get("11-457", 0))
            v[MAP["14a"]] = "\n".join(f"{k} {shown(x)}" for k, x in e["14a"].items() if x)
            v.update(zip(MAP["14b"], e["14b"]))
        for (at, amount), (code, x) in zip(MAP["12"], codes[:4]):
            v[at], v[amount] = code, shown(x)
        codes = codes[4:]
        for (st, acct, wages, tax), s in zip(MAP["states"], e["states"][n:n + 2]):
            v[st], v[acct] = s["state"], c["states"].get(s["state"], {}).get("account", "")
            v[wages], v[tax] = shown(s["wages"]), shown(s["tax"])
        for (wages, tax, name), x in zip(MAP["local"], e["local"][n:n + 2]):
            v[wages], v[tax], v[name] = shown(x["wages"]), shown(x["tax"]), x["name"]
        out.append(v)
    return out


def write(form: pathlib.Path, c: dict, e: dict, out: pathlib.Path, font: str = "courier") -> None:
    done = PdfWriter()
    names = {}
    for f in PdfReader(form).get_fields():
        m = re.search(r"\.(Copy.)\[0\]\.Copy._Top\[0\]\..*?([cf]2_\d+)\[0\]$", f)
        if m and m[1] in COPIES:
            names[m[1], m[2]] = f
    for v in sheets(c, e):
        vals = {}
        for copy in COPIES:
            for at, text in v.items():
                if text:
                    vals[box_name(names, copy, f"f2_{at:02d}")] = text
            for flag, box in CHECKS.items():
                if e[flag]:
                    vals[box_name(names, copy, box)] = "/1"
        filled = formfill.fill(str(form), vals, font=font, flatten=True, shrink=True)
        for i in employee_pages(form):
            top_half(done.add_page(filled.pages[i]))
    formfill.save(done, str(out))


def top_half(page: PageObject) -> None:
    """The IRS prints two W-2s to a page, for two employees. Paint over the lower one:
    left blank it looks unfinished, and filled in it looks like a second job."""
    wide, high = float(page.mediabox.width), float(page.mediabox.height)
    paint = DecodedStreamObject()
    paint.set_data(f"q 1 g 0 0 {wide} {high / 2} re f Q".encode())
    cover = PageObject.create_blank_page(width=wide, height=high)
    cover[NameObject("/Contents")] = paint
    page.merge_page(cover)


def box_name(names: dict, copy: str, box: str) -> str:
    if (copy, box) not in names:
        sys.exit(f"box {box} isn't on this form's {copy}: is it the {max(YEARS)} W-2?")
    return names[copy, box]


def employee_pages(form: pathlib.Path) -> list[int]:
    """Copy B to the page before Copy D: the three copies, each with its back."""
    pages = [p.extract_text() or "" for p in PdfReader(form).pages]
    first = next(i for i, t in enumerate(pages) if "FEDERAL Tax Return" in t and "Copy B" in t)
    last = next(i for i, t in enumerate(pages) if "Copy D" in t and "For Employer" in t)
    return list(range(first, last))
