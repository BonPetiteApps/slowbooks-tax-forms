"""Fill IRS Form 8825 (Rev. December 2025) from SlowBooks' P&L by Class.

  taxform 8825 <pl_by_class.csv> <config.json> <out.pdf> [--form f8825.pdf] [--flatten] [--font form]
  taxform 8825 --labels <out.pdf> [--form f8825.pdf]

pl_by_class.csv  SlowBooks' P&L by Class saved as CSV in the long layout (one row per
                 account and class): Reports > P&L by Class for the tax year, or
                 /api/reports/profit-loss-by-class/csv?start_date=..&end_date=..&layout=long
config.json      which classes are which property, which accounts go on which line,
                 and what the books don't hold (addresses, days, depreciation).
                 See examples/8825.example.json and the README.

Writes out.pdf and out_detail.csv: every amount behind every box, by property, line
and account. Line 17's accounts are listed there for Schedule A (Form 8825).
More than 8 properties: page 2 repeats for each further 4. The editable output
then comes as out.pdf plus out_p2-2.pdf, ...; --flatten gives one file.
"""
import argparse
import csv
import fnmatch
import json
import pathlib
import sys
from collections import defaultdict
from decimal import Decimal

from pypdf import PdfReader

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "common"))
import formfill  # noqa: E402

FORM_REV = "Rev. December 2025"
P1 = "topmostSubform[0].Page1[0]."
P2 = "topmostSubform[0].Page2[0]."
LINES = ["2a", "2b", "2c", "3", "4", "5", "6", "7", "8", "9", "10", "11", "12", "13",
         "14", "15", "16", "17", "18", "19"]
EXPENSE_LINES = [str(n) for n in range(3, 18)]
D0 = Decimal("0")
INCOME_SECTIONS = {"Income", "Other Income"}


# ---------------------------------------------------------------- field map
def field_map(form_path: str) -> dict:
    """Map the form's boxes by their structure: page 1 is properties A-D, each
    page-2 copy four more. Returns {"p1": {...}, "p2": {...}} where each has
    rows[i] = {a..e: field}, cells[line][i] = field, plus page-only fields."""
    m = {"p1": {"rows": [{} for _ in range(4)], "cells": defaultdict(dict)},
         "p2": {"rows": [{} for _ in range(4)], "cells": defaultdict(dict), "letters": [None] * 4,
                "head": [None] * 4}}
    rect = {}
    r = PdfReader(form_path)
    for page in r.pages:
        for a in page.get("/Annots") or []:
            a = a.get_object()
            parts, o = [], a
            while o is not None:
                if "/T" in o:
                    parts.append(o["/T"])
                o = o.get("/Parent")
                o = o.get_object() if o is not None else None
            rect[".".join(reversed(parts))] = float(a["/Rect"][0])
    for name in rect:  # the boxes themselves, not their parent groups
        pg = "p1" if name.startswith(P1) else "p2" if name.startswith(P2) else None
        if not pg:
            continue
        seg = name.split(".")
        if "Table_Line1[0]" in seg:
            row = seg[seg.index("Table_Line1[0]") + 1]
            i = ("ABCD".index(row[3]) if pg == "p1" else int(row[3]) - 1)
            col = next((s[4] for s in seg if s.startswith("Col_")), None)
            if col:
                m[pg]["rows"][i][col] = name
            else:
                m[pg]["letters"][i] = name
        elif "Table_Lines2-17[0]" in seg:
            line = seg[seg.index("Table_Lines2-17[0]") + 1]
            if line.startswith("HeaderRow"):
                m[pg]["head"].append(name)
            else:
                m[pg]["cells"][line[4:-3]][name] = rect[name]
    for pg in m:
        m[pg]["cells"] = {ln: [n for n, _ in sorted(c.items(), key=lambda kv: kv[1])]
                          for ln, c in m[pg]["cells"].items()}
    m["p2"]["head"] = sorted((h for h in m["p2"]["head"] if h), key=lambda n: rect[n])
    single = {"name": "f1_1[0]", "ein": "f1_2[0]", "20a": "f1_103[0]", "20b": "f1_104[0]",
              "21": "f1_105[0]", "22a": "f1_106[0]", "23": "f1_113[0]"}
    m["p1"].update({k: P1 + v for k, v in single.items()})
    m["p1"]["22b"] = [(P1 + f"Table_Line22b[0].Item{i}[0].f1_{105 + 2*i}[0]",
                       P1 + f"Table_Line22b[0].Item{i}[0].f1_{106 + 2*i}[0]") for i in (1, 2, 3)]
    for pg in ("p1", "p2"):
        bad = [ln for ln in LINES if len(m[pg]["cells"].get(ln, [])) != 4]
        if bad:
            sys.exit(f"{pg}: lines {bad} don't have 4 property boxes: a new revision? run --labels")
    return m


# ---------------------------------------------------------------- the books
def read_pl(path: str) -> tuple[list, str]:
    rows = list(csv.reader(open(path, encoding="utf-8-sig")))
    hdr = ["Section", "Account number", "Account name", "Class", "Amount"]
    try:
        start = next(i for i, r in enumerate(rows) if r[:5] == hdr)
    except StopIteration:
        sys.exit("not the long layout of P&L by Class: expected a header row "
                 + ",".join(hdr) + " (save it with layout=long)")
    period = next((r[1] for r in rows[:start] if r and r[0] == "Period"), "")
    out = []
    for r in rows[start + 1:]:
        if len(r) < 5 or not r[0]:  # blank lines and the Net Income rows
            continue
        out.append((r[0], r[2], r[3], Decimal(r[4].replace(",", ""))))
    return out, period


def matches(name: str, patterns) -> bool:
    return any(fnmatch.fnmatchcase(name, p) for p in patterns)


def in_class(cls: str, wanted: list, subclasses: bool) -> bool:
    return any(cls == w or (subclasses and cls.startswith(w + ":")) for w in wanted)


def compute(rows: list, cfg: dict) -> tuple[list, list, list]:
    """Per property: {line: Decimal}, the detail rows, and warnings."""
    warn, detail = [], []
    props = cfg["properties"]
    subclasses = cfg.get("include_subclasses", True)
    line_of = cfg["lines"]  # line -> [account patterns]
    bad = [ln for ln in line_of if ln not in ["2a", "2b"] + EXPENSE_LINES or ln in ("15", "16")]
    if bad:
        sys.exit(f"config lines {bad}: accounts can go on 2a, 2b and 3-14, 17 (15 and 16 are reserved)")
    ignore_classes = cfg.get("ignore_classes", [])
    ignore = cfg.get("ignore_accounts", [])
    shared = cfg.get("allocate_by_rents", [])
    amounts = [defaultdict(lambda: D0) for _ in props]
    guessed = {"2b": defaultdict(lambda: D0), "17": defaultdict(lambda: D0)}

    def line_for(section, account):
        for ln, pats in line_of.items():
            if matches(account, pats):
                return ln
        if matches(account, ignore):
            return None
        return "2b" if section in INCOME_SECTIONS else "17"

    def note_guess(ln, account, val):
        if not any(matches(account, pats) for pats in line_of.values()):
            guessed[ln][account] += val

    shared_rows, unplaced = [], defaultdict(lambda: D0)
    rental_accts = [p for ln in ("2a", "2b") for p in line_of.get(ln, [])]
    for section, account, cls, amt in rows:
        if in_class(cls, ignore_classes, subclasses):
            continue
        idx = [i for i, p in enumerate(props) if in_class(cls, p["classes"], subclasses)]
        if len(idx) > 1:
            sys.exit(f"class {cls} belongs to more than one property in the config")
        if idx:
            ln = line_for(section, account)
            if ln is None:
                continue
            sign = 1 if section in INCOME_SECTIONS else -1
            # income lines take income as +, expense lines take expenses as +
            val = amt if (ln in ("2a", "2b")) == (sign == 1) else -amt
            amounts[idx[0]][(ln, account)] += val
            note_guess(ln, account, val)
        elif in_class(cls, shared, subclasses):
            shared_rows.append((section, account, cls, amt))
        elif matches(account, rental_accts):
            unplaced[(cls, account)] += amt
    for (cls, account), amt in unplaced.items():
        warn.append(f"{account} {amt:,.2f} is in class '{cls}', which isn't a property: left out")

    # Shared costs, spread by each property's gross rents (line 2a)
    rents = [sum(v for (ln, _), v in a.items() if ln == "2a") for a in amounts]
    total_rent = sum(rents, D0)
    for section, account, cls, amt in shared_rows:
        ln = line_for(section, account)
        if ln is None:
            continue
        if total_rent <= 0:
            warn.append(f"no gross rents to spread '{cls}' {account} {amt:,.2f} by: left out")
            continue
        sign = 1 if section in INCOME_SECTIONS else -1
        val = amt if (ln in ("2a", "2b")) == (sign == 1) else -amt
        note_guess(ln, account, val)
        left = val
        live = [i for i, r in enumerate(rents) if r > 0]
        for n, i in enumerate(live):
            part = left if n == len(live) - 1 else (val * rents[i] / total_rent).quantize(Decimal("0.01"))
            left -= part
            amounts[i][(ln, f"{account} (shared: {cls})")] += part

    for ln, what in (("2b", "other income"), ("17", "other deductions")):
        for account, amt in sorted(guessed[ln].items()):
            warn.append(f"'{account}' {amt:,.2f} matches no line in the config: put on {ln} ({what})")

    results, missing = [], defaultdict(list)
    for i, p in enumerate(props):
        L = defaultdict(lambda: D0)
        for (ln, account), v in amounts[i].items():
            L[ln] += v
            detail.append((p["letter"], ln, account, v))
        if "depreciation" in p:
            L["14"] += Decimal(str(p["depreciation"]))
            detail.append((p["letter"], "14", "(config: depreciation)", Decimal(str(p["depreciation"]))))
        for ln, v in p.get("lines", {}).items():  # per-property overrides
            L[ln] = Decimal(str(v))
            detail.append((p["letter"], ln, "(config: override)", Decimal(str(v))))
        # whole dollars per box; totals from the rounded boxes so each column foots
        W = {ln: formfill.whole_dollars(L[ln]) for ln in ["2a", "2b"] + EXPENSE_LINES}
        W["2c"] = W["2a"] + W["2b"]
        W["18"] = sum(W[ln] for ln in EXPENSE_LINES)
        W["19"] = W["2c"] - W["18"]
        for ln in EXPENSE_LINES + ["2a", "2b"]:
            if W[ln] < 0:
                warn.append(f"property {p['letter']} line {ln} is negative ({W[ln]}): check its accounts")
        if "depreciation" not in p and "14" not in p.get("lines", {}):
            missing["depreciation (line 14; the books usually don't carry it)"].append(p["letter"])
        for k in ("address", "type", "fair_rental_days"):
            if not p.get(k):
                missing[k].append(p["letter"])
        results.append(W)
    for k, letters in missing.items():
        warn.append(f"{k} not in the config for properties {', '.join(letters)}")
    return results, detail, warn


# ---------------------------------------------------------------- filling
def two_lines(address: str) -> str:
    """The address box has two lines: street, then city/state/ZIP. Break at
    the first comma unless the config already has a line break."""
    if "\n" in address or "," not in address:
        return address
    street, rest = address.split(",", 1)
    return street.strip() + "\n" + rest.strip()


def values(m: dict, cfg: dict, results: list) -> list:
    """A dict of field values per output page set: [page1+page2, extra page 2, ...]."""
    props = cfg["properties"]
    sets = []
    for _ in range(1 + max(0, (len(props) - 8 + 3) // 4)):  # A-H, then 4 per extra page 2
        sets.append({})
    for i, (p, W) in enumerate(zip(props, results)):
        if i < 4:
            pg, vals, j = "p1", sets[0], i
        else:
            pg, j = "p2", (i - 4) % 4
            vals = sets[0] if i < 8 else sets[(i - 8) // 4 + 1]
        row = m[pg]["rows"][j]
        vals[row["a"]] = two_lines(p.get("address", ""))
        vals[row["b"]] = str(p.get("type", ""))
        vals[row["c"]] = p.get("other_code", "")
        vals[row["d"]] = str(p.get("fair_rental_days", ""))
        vals[row["e"]] = str(p.get("personal_use_days", ""))
        if pg == "p2":
            vals[m["p2"]["letters"][j]] = p["letter"]
            vals[m["p2"]["head"][j]] = p["letter"]
        for ln in LINES:
            if W[ln] != 0 or ln in ("2c", "18", "19"):
                vals[m[pg]["cells"][ln][j]] = formfill.fmt_whole(W[ln])
    p1 = m["p1"]
    s = sets[0]
    s[p1["name"]] = cfg.get("name", "")
    s[p1["ein"]] = cfg.get("ein", "")
    t20a = sum(W["2c"] for W in results)
    t20b = sum(W["18"] for W in results)
    l21, l22a = int(cfg.get("line21", 0)), int(cfg.get("line22a", 0))
    s[p1["20a"]] = formfill.fmt_whole(t20a)
    s[p1["20b"]] = formfill.fmt_whole(t20b)  # printed inside ( ) on the form
    if l21:
        s[p1["21"]] = formfill.fmt_whole(l21)
    if l22a:
        s[p1["22a"]] = formfill.fmt_whole(l22a)
    for (fn, fe), item in zip(p1["22b"], cfg.get("line22b", [])):
        s[fn], s[fe] = item.get("name", ""), item.get("ein", "")
    s[p1["23"]] = formfill.fmt_whole(t20a - t20b + l21 + l22a)
    return sets


def label_values(m: dict) -> dict:
    v = {}
    for pg, letters in (("p1", "ABCD"), ("p2", "EFGH")):
        for j, L in enumerate(letters):
            for col, f in m[pg]["rows"][j].items():
                v[f] = f"{L}:{col}"
            for ln in LINES:
                v[m[pg]["cells"][ln][j]] = f"{L}{ln}"
        if pg == "p2":
            for j, L in enumerate(letters):
                v[m["p2"]["letters"][j]] = L
                v[m["p2"]["head"][j]] = f"hd{L}"
    p1 = m["p1"]
    for k in ("name", "ein", "20a", "20b", "21", "22a", "23"):
        v[p1[k]] = k
    for i, (fn, fe) in enumerate(p1["22b"], 1):
        v[fn], v[fe] = f"22b{i} name", f"22b{i} ein"
    return v


def main():
    ap = argparse.ArgumentParser(prog="taxform 8825", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pl", nargs="?")
    ap.add_argument("config", nargs="?")
    ap.add_argument("out", nargs="?")
    ap.add_argument("--form", default=str(ROOT / "forms" / "f8825.pdf"))
    ap.add_argument("--labels", metavar="OUT")
    ap.add_argument("--font", choices=("courier", "form"), default="courier")
    ap.add_argument("--flatten", action="store_true")
    a = ap.parse_args()
    formfill.need_form(a.form)
    formfill.check_revision(a.form, FORM_REV)
    m = field_map(a.form)
    if a.labels:
        formfill.save(formfill.fill(a.form, label_values(m), a.font), a.labels)
        print("wrote", a.labels)
        return
    if not (a.pl and a.config and a.out):
        ap.error("pl_by_class.csv, config.json and out.pdf are required")
    cfg = json.load(open(a.config))
    for i, p in enumerate(cfg["properties"]):
        p["letter"] = p.get("letter") or (chr(65 + i) if i < 26 else f"A{chr(65 + i - 26)}")
    rows, period = read_pl(a.pl)
    results, detail, warn = compute(rows, cfg)
    if cfg.get("year") and str(cfg["year"]) not in period:
        warn.insert(0, f"the P&L's period ({period}) isn't the config's year {cfg['year']}")
    sets = values(m, cfg, results)
    stem = a.out[:-4] if a.out.lower().endswith(".pdf") else a.out
    if a.flatten or len(sets) == 1:
        main_w = formfill.fill(a.form, sets[0], a.font, a.flatten)
        for extra in sets[1:]:  # only page 2 of each extra copy
            w = formfill.fill(a.form, extra, a.font, True)
            main_w.add_page(w.pages[1])
        formfill.save(main_w, a.out)
        print("wrote", a.out)
    else:
        formfill.save(formfill.fill(a.form, sets[0], a.font), a.out)
        print("wrote", a.out)
        for n, extra in enumerate(sets[1:], 2):
            w = formfill.fill(a.form, extra, a.font)
            w.remove_page(0)
            formfill.save(w, f"{stem}_p2-{n}.pdf")
            print(f"wrote {stem}_p2-{n}.pdf (page 2 again, for the next 4 properties)")
    with open(stem + "_detail.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["Property", "Address", "Line", "Account", "Amount"])
        addr = {p["letter"]: p.get("address", "").replace("\n", ", ") for p in cfg["properties"]}
        for letter, ln, account, v in sorted(detail, key=lambda d: (d[0], LINES.index(d[1]), d[2])):
            w.writerow([letter, addr[letter], ln, account, f"{v:.2f}"])
    print("wrote", stem + "_detail.csv")
    for p, W in zip(cfg["properties"], results):
        print(f"  {p['letter']}  rents {W['2a']:>9,}  expenses {W['18']:>9,}  net {W['19']:>9,}  "
              f"{(p.get('address') or p['classes'][0]).replace(chr(10), ', ')}")
    for msg in warn:
        print("check:", msg)


if __name__ == "__main__":
    main()
