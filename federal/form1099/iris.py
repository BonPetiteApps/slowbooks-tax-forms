"""The .csv file the IRS's IRIS Taxpayer Portal takes for 1099s.

The IRS gives out a template for each form and year, and says to use only that. So this
fills in the template you downloaded: each value goes under the column with its name,
wherever that is, and if a value has no column nothing is written. The formats are from
the IRS's Template Formatting Guidelines for 2025; COLUMNS_2025 is that year's columns,
used by the tests.
"""
import csv
import io
import re
import sys
from decimal import Decimal

import tax_ids
from figures_1099 import BOXES, clean, total

AT_ONCE = 100  # the most forms the portal submits in one go
NAME, NAME2, PLACE = "-#()&'", "-#()&'/%", "-/"
WHO = ("TIN Type", "Taxpayer ID Number", "Name Type", "Business or Entity Name Line 1",
       "Business or Entity Name Line 2", "First Name", "Middle Name", "Last Name (Surname)", "Suffix", "Country",
       "Address Line 1", "Address Line 2", "City/Town", "State/Province/Territory", "ZIP/Postal Code")
STATE = ("", " - State Tax Withheld", " - State/Payer state number", " - State income",
         " - Local income tax withheld", " - Special Data Entries")
CFSF = "Combined Federal/State Filing (CF/SF) Check all states that apply."
BOX_COLUMNS_2025 = {
    "NEC": ("Box 1 - Nonemployee compensation", "Box 2 - Payer made direct sales totaling $5,000 or more of consumer "
            "products to recipient for resale", "Box 3 - Excess golden parachute payments",
            "Box 4 - Federal income tax withheld"),
    "MISC": ("Box 1 - Rents", "Box 2 - Royalties", "Box 3 - Other income", "Box 4 - Federal income tax withheld",
             "Box 5 - Fishing boat proceeds", "Box 6 - Medical and health care payments",
             "Box 7 - Direct sales of $5,000 or more of consumer products to a recipient for resale",
             "Box 8 - Substitute payments in lieu of dividends or interest", "Box 9 - Crop insurance proceeds",
             "Box 10 - Gross proceeds paid to an attorney", "Box 11 - Fish purchased for resale",
             "Box 12 - Section 409A deferrals", "Box 15 - Nonqualified deferred compensation")}
COLUMNS_2025 = {f: ["Form Type", "Tax Year", *("Payer " + w for w in WHO), "Payer Phone Type", "Payer Phone",
                    *("Recipient " + w for w in WHO), "Office Code", "Form Account Number",
                    *(("FATCA Filing Requirements",) if f == "MISC" else ()), "2nd TIN Notice", *BOX_COLUMNS_2025[f],
                    CFSF, *("State 1" + s for s in STATE), *("State 2" + s for s in STATE)] for f in BOXES}
# A word each box's column has to have, so a renumbered box can't get another's amount
WORD = {"NEC": {"1a": "nonemployee", "1d": "overtime", "3": "parachute", "4": "federal income tax"},
        "MISC": {"1": "rents", "2": "royalties", "3": "other income", "4": "federal income tax", "5": "fishing boat",
                 "6": "medical", "8": "substitute", "9": "crop", "10": "attorney", "11": "fish purchased", "12": "409a",
                 "14": "overtime", "15": "nonqualified"}}


def plain(header: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9]+", " ", header.lower()).split())


def field_of(header: str, form: str) -> str | None:
    """Which of our values goes under this column, or None for one we don't fill."""
    h = plain(header)
    if m := re.match(r"box (\d+[a-d]?)\b", h):
        box = "1a" if form == "NEC" and m[1] == "1" else m[1]
        word = WORD[form].get(box)
        if word and word not in h:
            sys.exit(f"the template's column {header!r} isn't what box {box} was: the IRS changed the form. "
                     "Nothing was written")
        return f"box {box}" if word else "no" if "direct sales" in h else None
    if h in ("2nd tin notice", "fatca filing requirements", "fatca filing requirement"):
        return "no"
    if h.startswith("combined federal state filing"):
        return "combined"
    return KNOWN.get(h)


KNOWN = {plain(c): plain(c) for c in COLUMNS_2025["MISC"] if not c.startswith(("Box", "Combined", "FATCA", "2nd"))}


def place(p: dict, side: str) -> dict:
    return {f"{side} country": "US", f"{side} address line 1": clean(p["address"], PLACE),
            f"{side} address line 2": clean(p["address2"], PLACE),
            f"{side} city town": " ".join(re.sub(r"[^A-Za-z ]", " ", clean(p["city"], "")).split()),
            f"{side} state province territory": p["state"].upper(), f"{side} zip postal code": tax_ids.digits(p["zip"])}


def business(name: str, name2: str, side: str) -> dict:
    """A name on IRIS's two lines of 40, broken between words."""
    one, two = clean(name, NAME), clean(name2, NAME2)
    if len(one) > 40:
        cut = one.rfind(" ", 0, 41)
        cut = cut if cut > 0 else 40
        one, two = one[:cut].strip(), one[cut:].strip()
    return {f"{side} name type": "B", f"{side} business or entity name line 1": one,
            f"{side} business or entity name line 2": two}


def values(year: int, payer: dict, f: dict) -> dict:
    v, st = f["vendor"], f["state"]
    phone = tax_ids.digits(payer["phone"])
    out = {"form type": f"1099-{f['form']}", "tax year": str(year), "payer tin type": "EIN",
           "payer taxpayer id number": tax_ids.written(payer["ein"], "EIN"), **business(payer["name"], "", "payer"),
           **place(payer, "payer"), "payer phone type": "D" if phone else "", "payer phone": phone,
           **place(v, "recipient"), "form account number": account(v), "no": "N",
           "combined": ",".join(payer["combined"])}
    if v["tax_id"]:
        out.update({"recipient tin type": v["tin_type"],
                    "recipient taxpayer id number": tax_ids.written(v["tax_id"], v["tin_type"])})
    if v["person"]:
        out.update({"recipient name type": "I", "recipient first name": clean(v["first"], "-"),
                    "recipient middle name": clean(v["middle"], "-"),
                    "recipient last name surname": clean(v["last"], "-"), "recipient suffix": clean(v["suffix"], "-")})
    else:
        out.update(business(v["name"] or v["who"], v["name2"], "recipient"))
    out.update({f"box {b}": f"{x:.2f}" for b, x in f["box"].items()})
    if st:
        out.update({"state 1": st["state"], "state 1 state payer state number": clean(st["account"], "").replace(" ", ""),
                    "state 1 state tax withheld": f"{st['withheld']:.2f}" if st["withheld"] else "",
                    "state 1 state income": f"{st['income']:.2f}" if st["income"] else ""})
    return out


def account(v: dict) -> str:
    """Tells a vendor's forms apart if you ever send a correction."""
    return "SB" + re.sub(r"[^A-Za-z0-9]", "", v["id"])[:18]


def fill(template: bytes, year: int, payer: dict, forms: list[dict], form: str) -> list[bytes]:
    """The template with a line for each form, as one file for every 100."""
    bom = template.startswith(b"\xef\xbb\xbf")
    try:
        rows = list(csv.reader(io.StringIO(template.decode("utf-8-sig"), newline="")))
    except UnicodeDecodeError:
        sys.exit("the template isn't a .csv file: save it from IRIS as it is, without opening it in a spreadsheet")
    at = next((i for i, r in enumerate(rows) if "tax year" in map(plain, r)), None)
    if at is None:
        sys.exit("the template has no Tax Year column: is it the one from IRIS?")
    headers = rows[at]
    while headers and not headers[-1].strip():
        headers.pop()
    fields = [field_of(h, form) for h in headers]
    twice = {x for x in fields if x and x != "no" and fields.count(x) > 1}
    if twice:
        sys.exit(f"the template has two columns for {', '.join(sorted(twice))}. Nothing was written")
    lines = []
    for f in (f for f in forms if f["form"] == form):
        vals = values(year, payer, f)
        lost = [k for k, x in vals.items() if x and x != "N" and k not in fields]
        if lost:
            sys.exit(f"the template has no column for {', '.join(lost)}: is it the {year} 1099-{form} one? "
                     "Nothing was written")
        empty = [h for h, k in zip(headers, fields) if h.strip().endswith("*") and not vals.get(k or "")]
        if empty:
            sys.exit(f"{f['vendor']['who']}: the template needs {', '.join(empty)}. Nothing was written")
        lines.append([vals.get(k, "") if k else "" for k in fields])
    out = []
    for i in range(0, len(lines), AT_ONCE):
        text = io.StringIO(newline="")
        csv.writer(text, lineterminator="\r\n").writerows([*rows[:at], headers, *lines[i:i + AT_ONCE]])
        out.append((b"\xef\xbb\xbf" if bom else b"") + text.getvalue().encode())
    check(out, forms, form, at)
    return out


def check(files: list[bytes], forms: list[dict], form: str, at: int) -> None:
    """Read it back: every box has to add to what the worksheet says."""
    added = dict.fromkeys(BOXES[form], Decimal(0))
    count = 0
    for data in files:
        rows = list(csv.reader(io.StringIO(data.decode("utf-8-sig"), newline="")))[at:]
        fields = [field_of(h, form) for h in rows[0]]
        count += len(rows) - 1
        for row in rows[1:]:
            for k, x in zip(fields, row):
                if x and k and k.startswith("box "):
                    added[k[4:]] += Decimal(x)
    if count != sum(f["form"] == form for f in forms) or any(x != total(forms, form, b) for b, x in added.items()):
        sys.exit("the file doesn't add up to the worksheet: this is a bug, nothing was written")


def unfilled(template: bytes, form: str) -> list[str]:
    """Columns this script knows nothing about, to mention."""
    rows = csv.reader(io.StringIO(template.decode("utf-8-sig"), newline=""))
    headers = next(r for r in rows if "tax year" in map(plain, r))
    return [h for h in headers if h.strip() and not field_of(h, form)]
