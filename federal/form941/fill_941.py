"""Fill the IRS Form 941 PDF (Rev. March 2026) from SlowBooks' 941 figures.

  fill_941.py <data.json> <out.pdf> [--inputs inputs.json] [--form f941.pdf]
  fill_941.py --labels <out.pdf> [--form f941.pdf]

data.json   what gather_941.py writes (SlowBooks' figures, company, line 1, month
            liabilities), or the figures alone, saved from SlowBooks'
            /api/tax-forms/941?year=Y&quarter=Q (then the company comes from
            inputs.company and line 16 months from inputs.lines).
inputs.json what SlowBooks does not have (all optional, see examples/941-inputs.example.json):
  deposits (line 13), deposit_schedule ("small" | "monthly" | "semiweekly"),
  overpayment ("apply" | "refund"), trade_name, signer_name, signer_title,
  signer_phone, designee {name, phone, pin} or null for "No",
  company {...} to override any company field, lines {"1": 2, "5b": ...} to
  override any line.
--labels    writes a check copy: every box shows which line this script
            thinks it is ("2$" dollars of line 2, "2c" its cents).

The output stays a fillable form: open it, check it, change anything, sign.
The IRS revises the 941 often: rerun --labels on each new download and look.
"""
import argparse
import json
import pathlib
import re
import sys
from decimal import Decimal

from pypdf import PdfReader

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "common"))
import formfill  # noqa: E402

FORM_REV = "Rev. March 2026"
P1 = "topmostSubform[0].Page1[0]."
P2 = "topmostSubform[0].Page2[0]."
P3 = "topmostSubform[0].Page3[0]."
HDR = P1 + "Header[0].EntityArea[0]."

# Amount lines: line -> (dollars field, cents field)
AMOUNTS = {
    "2": ("f1_13", "f1_14"), "3": ("f1_15", "f1_16"),
    "5a1": ("f1_17", "f1_18"), "5a": ("f1_19", "f1_20"),
    "5b1": ("f1_21", "f1_22"), "5b": ("f1_23", "f1_24"),
    "5c1": ("f1_25", "f1_26"), "5c": ("f1_27", "f1_28"),
    "5d1": ("f1_29", "f1_30"), "5d": ("f1_31", "f1_32"),
    "5e": ("f1_33", "f1_34"), "5f": ("f1_35", "f1_36"),
    "6": ("f1_37", "f1_38"), "7": ("f1_39", "f1_40"),
    "8": ("f1_41", "f1_42"), "9": ("f1_43", "f1_44"),
    "10": ("f1_45", "f1_46"), "11": ("f1_47", "f1_48"),
    "12": ("f1_49", "f1_50"), "13": ("f1_51", "f1_52"),
    "14": ("f1_53", "f1_54"), "15": ("f1_55", "f1_56"),
}
AMOUNT_FIELDS = {k: (P1 + d + "[0]", P1 + c + "[0]") for k, (d, c) in AMOUNTS.items()}
MONTH_FIELDS = {f"16m{i+1}": (P2 + f"f2_{2*i+1}[0]", P2 + f"f2_{2*i+2}[0]") for i in range(4)}
MONTH_FIELDS["16tot"] = MONTH_FIELDS.pop("16m4")
VOUCHER_AMOUNT = (P3 + "f4_2[0]", P3 + "f4_3[0]")

TEXT = {
    "ein2": [HDR + "f1_1[0]", P2 + "EIN_Number[0].f1_1[0]", P3 + "EIN_Number[0].f1_1[0]"],
    "ein7": [HDR + "f1_2[0]", P2 + "EIN_Number[0].f1_2[0]", P3 + "EIN_Number[0].f1_2[0]"],
    "name": [HDR + "f1_3[0]", P2 + "Name_ReadOrder[0].f1_3[0]"],
    "trade_name": [HDR + "f1_4[0]"],
    "address": [HDR + "f1_5[0]"],
    "city": [HDR + "f1_6[0]"], "state": [HDR + "f1_7[0]"], "zip": [HDR + "f1_8[0]"],
    "line1": [P1 + "f1_12[0]"],
    "designee_name": [P2 + "f2_10[0]"], "designee_phone": [P2 + "f2_11[0]"],
    "designee_pin": [P2 + "f2_12[0]"],
    "signer_name": [P2 + "f2_13[0]"], "signer_title": [P2 + "f2_14[0]"],
    "signer_phone": [P2 + "f2_15[0]"],
    "v_name": [P3 + "f1_3[0]"], "v_address": [P3 + "f4_5[0]"], "v_citystzip": [P3 + "f4_6[0]"],
}
# Check boxes: key -> (field, on-value)
CHECKS = {
    **{f"q{q}": (P1 + f"Header[0].ReportForQuarter[0].c1_1[{q-1}]", f"/{q}") for q in (1, 2, 3, 4)},
    "line4": (P1 + "c1_3[0]", "/1"),
    "15apply": (P1 + "c1_4[0]", "/1"), "15refund": (P1 + "c1_4[1]", "/2"),
    "16small": (P2 + "c2_1[0]", "/1"), "16monthly": (P2 + "c2_1[1]", "/2"),
    "16semiweekly": (P2 + "c2_1[2]", "/3"),
    "designee_yes": (P2 + "c2_4[0]", "/1"), "designee_no": (P2 + "c2_4[1]", "/2"),
    **{f"vq{q}": (P3 + f"Line3_ReadOrder[0].c4_1[{q-1}]", f"/{q}") for q in (1, 2, 3, 4)},
}

# SlowBooks' compute_941 keys -> form lines
FROM_SLOWBOOKS = {
    "2": "total_wages", "3": "federal_income_tax_withheld",
    "5a1": "social_security_wages", "5a": "social_security_tax",
    "5c1": "medicare_wages", "5c": "medicare_tax",
    "5d1": "additional_medicare_wages", "5d": "additional_medicare_tax",
    "5e": "total_fica_tax", "6": "total_tax_before_adjustments",
    "7": "fractions_of_cents", "10": "total_tax_liability",
}
# IRS: "Leave blank any data field (except lines 1, 2, and 12) with a value of zero."
ALWAYS_SHOWN = {"2", "12"}

# What an inputs file may hold, so a name this script doesn't know is said, not skipped
INPUT_KEYS = {"deposits", "deposit_schedule", "overpayment", "trade_name", "signer_name",
              "signer_title", "signer_phone", "designee", "company", "lines"}
WORKED_OUT = {"12": "line 10 less line 11", "13": "set 'deposits' instead",
              "14": "line 12 less the deposits", "15": "the deposits less line 12"}
LINE_KEYS = (set(AMOUNTS) - set(WORKED_OUT)) | {"1", "16m1", "16m2", "16m3"}


def unused_inputs(inp: dict) -> list[str]:
    out = [f"'{k}' in the inputs file isn't a setting this script knows: ignored"
           for k in inp if k not in INPUT_KEYS]
    for k in inp.get("lines", {}):
        if k in WORKED_OUT:
            out.append(f"line {k} in the inputs file is ignored: it is always worked out ({WORKED_OUT[k]})")
        elif k not in LINE_KEYS:
            out.append(f"'{k}' under lines in the inputs file isn't a line this script fills: ignored "
                       f"(it knows {', '.join(sorted(LINE_KEYS))})")
    return out

D0 = Decimal("0")


def dollars_cents(v: Decimal) -> tuple[str, str]:
    v = v.quantize(Decimal("0.01"))
    sign = "-" if v < 0 else ""
    whole, cents = divmod(abs(v) * 100, 100)
    return f"{sign}{int(whole):,}", f"{int(cents):02d}"


def build_values(data: dict, inp: dict) -> tuple[dict, list[str]]:
    form, company = data["form"], {**data["company"], **inp.get("company", {})}
    over = {k: Decimal(str(v)) for k, v in inp.get("lines", {}).items() if k in LINE_KEYS - {"1"}}
    warn = unused_inputs(inp)
    q = int(form["quarter"])
    L = {k: Decimal(str(form[src])) for k, src in FROM_SLOWBOOKS.items()}
    L.update(over)
    for k in ("5b1", "5b", "5f", "8", "9", "11"):
        L.setdefault(k, D0)
    # The form's own arithmetic, checked rather than trusted
    if "10" not in over:
        L["10"] = L["6"] + L["7"] + L["8"] + L["9"]
    L["12"] = L["10"] - L["11"]
    for line, want in (("5e", L["5a"] + L["5b"] + L["5c"] + L["5d"]),
                       ("6", L["3"] + L["5e"] + L["5f"])):
        if L[line] != want:
            warn.append(f"line {line} is {L[line]} but its parts add to {want}")
    if L["10"] != Decimal(str(form["total_tax_liability"])) and "10" not in over:
        warn.append(f"line 10 {L['10']} differs from SlowBooks' {form['total_tax_liability']}")
    deposits = Decimal(str(inp.get("deposits", "0")))
    L["13"] = deposits
    L["14"] = max(L["12"] - deposits, D0)
    L["15"] = max(deposits - L["12"], D0)
    if "deposits" not in inp:
        warn.append("line 13 (deposits) not given: line 14 shows all of line 12 as due")

    vals: dict[str, str] = {}
    checks: set[str] = {f"q{q}"}
    for k, (fd, fc) in AMOUNT_FIELDS.items():
        if k not in ALWAYS_SHOWN and L.get(k, D0) == 0:
            continue
        vals[fd], vals[fc] = dollars_cents(L[k])
    if L["15"] > 0:
        checks.add("15refund" if inp.get("overpayment") == "refund" else "15apply")

    line1 = inp.get("lines", {}).get("1", data.get("line1"))
    if line1 is None:
        line1 = form["num_employees"]
        warn.append(f"line 1 is {line1}, everyone paid in the quarter: the IRS wants those paid for "
                    "the pay period that includes the 12th of its last month")
    ein = "".join(ch for ch in str(company.get("ein") or "") if ch.isdigit())
    if len(ein) != 9:
        warn.append("company EIN is not 9 digits: EIN left blank")
        ein = ""
    text = {
        "ein2": ein[:2], "ein7": ein[2:], "name": company.get("name", ""),
        "trade_name": inp.get("trade_name", ""), "address": company.get("address", ""),
        "city": company.get("city", ""), "state": company.get("state", ""),
        "zip": company.get("zip", ""), "line1": str(line1),
        "signer_name": inp.get("signer_name", ""), "signer_title": inp.get("signer_title", ""),
        "signer_phone": inp.get("signer_phone", company.get("phone", "")),
    }
    if not company.get("city") or not company.get("zip"):
        warn.append("company city or ZIP is blank: set them in Settings or in inputs.company")

    # Line 16: deposit schedule
    sched = inp.get("deposit_schedule") or ("small" if L["12"] < 2500 else "monthly")
    if "deposit_schedule" not in inp:
        warn.append(f"deposit_schedule not given: chose '{sched}' from line 12 alone "
                    "(the prior quarter's line 12 also counts; see the line 16 instructions)")
    checks.add("16" + sched)
    if sched == "monthly":
        months = [Decimal(m) for m in data.get("month_liability") or ("0", "0", "0")]
        months = [over.get(f"16m{i}", m) for i, m in enumerate(months, 1)]
        for i, m in enumerate(months):
            if m != 0:  # blank when zero; the total always shows
                vals.update(zip(MONTH_FIELDS[f"16m{i+1}"], dollars_cents(m)))
        vals.update(zip(MONTH_FIELDS["16tot"], dollars_cents(sum(months, D0))))
        if sum(months, D0) != L["12"]:
            warn.append(f"line 16 months add to {sum(months, D0)}, line 12 is {L['12']}: "
                        "the total must equal line 12 (openings can't be split by month)")
    elif sched == "semiweekly":
        warn.append("semiweekly depositor: Schedule B (Form 941) is not produced, fill it separately")

    # Part 4 designee
    d = inp.get("designee")
    if d:
        checks.add("designee_yes")
        text.update(designee_name=d.get("name", ""), designee_phone=d.get("phone", ""),
                    designee_pin=str(d.get("pin", "")))
    else:
        checks.add("designee_no")

    # Voucher (page 3) only when there's a balance due
    if L["14"] > 0:
        vals.update(zip(VOUCHER_AMOUNT, dollars_cents(L["14"])))
        checks.add(f"vq{q}")
        text["v_name"] = company.get("name", "")
        text["v_address"] = company.get("address", "")
        text["v_citystzip"] = " ".join(x for x in (company.get("city", ""), company.get("state", ""),
                                                   company.get("zip", "")) if x)
    for key, fields in TEXT.items():
        if text.get(key):
            for f in fields:
                vals[f] = text[key]
    for key in checks:
        f, on = CHECKS[key]
        vals[f] = on
    return vals, warn


def label_values(all_fields: dict) -> dict:
    vals = {}
    for k, (fd, fc) in {**AMOUNT_FIELDS, **MONTH_FIELDS, "V": VOUCHER_AMOUNT}.items():
        vals[fd], vals[fc] = f"{k}$", f"{k}c"
    for key, fields in TEXT.items():
        for f in fields:
            vals[f] = key
    for key, (f, on) in CHECKS.items():
        vals[f] = on
    for f in all_fields:  # boxes this script doesn't use: show their raw name
        if f not in vals and all_fields[f].get("/FT") == "/Tx":
            vals[f] = "[" + f.split(".")[-1] + "]"
    return vals


def write(form_path: str, vals: dict, out: str, font: str = "courier", flatten: bool = False) -> None:
    formfill.save(formfill.fill(form_path, vals, font, flatten), out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("data", nargs="?")
    ap.add_argument("out", nargs="?")
    ap.add_argument("--inputs")
    ap.add_argument("--form", default=str(ROOT / "forms" / "f941.pdf"))
    ap.add_argument("--labels", metavar="OUT")
    ap.add_argument("--font", choices=("courier", "form"), default="courier",
                    help="courier (IRS preference, default) or the form's own Times")
    ap.add_argument("--flatten", action="store_true",
                    help="print the values into the page: looks the same everywhere, no longer editable")
    a = ap.parse_args()
    formfill.need_form(a.form)
    text = " ".join((p.extract_text() or "")[:400] for p in PdfReader(a.form).pages[:1])
    if FORM_REV not in text:
        print(f"WARNING: this form isn't the {FORM_REV} revision this map was made for; "
              "run --labels and check every box", file=sys.stderr)
    if a.labels:
        write(a.form, label_values(PdfReader(a.form).get_fields()), a.labels, a.font)
        print("wrote", a.labels)
        return
    if not (a.data and a.out):
        ap.error("data.json and out.pdf are required")
    data = json.load(open(a.data))
    if "form" not in data:  # saved straight from /api/tax-forms/941: figures only
        data = {"form": data, "company": {}, "month_liability": []}
    inp = json.load(open(a.inputs)) if a.inputs else {}
    vals, warn = build_values(data, inp)
    m = re.search(r"941 for (\d{4})", text)
    if m and int(m.group(1)) != int(data["form"]["year"]):
        warn.insert(0, f"this is the {m.group(1)} form but the figures are for "
                       f"{data['form']['year']}: download that year's 941 from irs.gov")
    write(a.form, vals, a.out, a.font, a.flatten)
    for w in warn:
        print("check:", w)
    print("wrote", a.out)


if __name__ == "__main__":
    main()
