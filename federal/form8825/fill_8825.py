"""Form 8825's box map and arithmetic (Rev. December 2025): from SlowBooks' P&L by
Class and your inputs to the text in each box. Run it with ./taxform 8825."""
import fnmatch
import sys
from collections import defaultdict
from decimal import Decimal, InvalidOperation

from pypdf import PdfReader

import formfill

FORM_REV = "Rev. December 2025"
P1 = "topmostSubform[0].Page1[0]."
P2 = "topmostSubform[0].Page2[0]."
LINES = ["2a", "2b", "2c", "3", "4", "5", "6", "7", "8", "9", "10", "11", "12", "13",
         "14", "15", "16", "17", "18", "19"]
EXPENSE_LINES = [str(n) for n in range(3, 18)]
D0 = Decimal("0")
ACCOUNT_LINES = ["2a", "2b"] + [ln for ln in EXPENSE_LINES if ln not in ("15", "16")]  # 15, 16: reserved
INCOME_SECTIONS = {"income", "other_income"}
CONFIG_KEYS = {"name", "ein", "year", "include_subclasses", "allocate_by_rents", "ignore_classes",
               "ignore_accounts", "lines", "properties", "line21", "line22a", "line22b"}
PROPERTY_KEYS = {"classes", "address", "type", "other_code", "fair_rental_days", "personal_use_days",
                 "depreciation", "lines", "letter"}
# A starting point: common account names. "Parent*" takes in its sub-accounts
LINES_STARTER = {
    "2a": ["Rental Income*"], "3": ["Advertising*"], "4": ["Auto*", "Travel*"], "5": ["Cleaning*"],
    "6": ["Commissions*", "Management Fees*"], "7": ["Insurance*"], "8": ["Mortgage Interest*"],
    "9": ["Legal*", "Accounting*"], "10": ["Property Taxes*"], "11": ["Repairs*"], "12": ["Utilities*"]}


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
def amounts(pl: dict) -> list[dict]:
    """SlowBooks' P&L by Class grid as one row per account and class."""
    classes = [c["class_name"] for c in pl["classes"]]
    return [{"section": section, "account": a.get("account_path") or a["account_name"], "class": cls,
             "amount": str(amt)}
            for section, accounts in pl["accounts"].items() for a in accounts
            for cls, amt in zip(classes, a["amounts"], strict=True) if amt]


def book_rows(data: dict) -> list[tuple]:
    return [(r["section"], r["account"], r["class"], Decimal(r["amount"])) for r in data["amounts"]]


def net(section: str, amount: Decimal) -> Decimal:
    return amount if section in INCOME_SECTIONS else -amount


def number(v, what: str) -> Decimal:
    try:
        n = Decimal(str(v if v not in (None, "") else 0).replace(",", "").replace("$", ""))
    except InvalidOperation:
        n = Decimal("NaN")
    if not n.is_finite():
        sys.exit(f"inputs.json: {what} should be a number, not {v!r}")
    return n


def check_inputs(cfg: dict) -> list[str]:
    """Stops at what can't be used; returns the names that aren't."""
    props = cfg.get("properties")
    if not isinstance(props, list) or not all(isinstance(p, dict) for p in props) or not props:
        sys.exit("inputs.json: properties should list at least one property")
    if not isinstance(cfg.get("lines"), dict):
        sys.exit("inputs.json: lines should say which accounts go on which line")
    lists = [(cfg.get(k) or [], k) for k in ("allocate_by_rents", "ignore_classes", "ignore_accounts")]
    lists += [(v, f"lines {k}") for k, v in cfg["lines"].items()]
    lists += [(p.get("classes"), f"property {n}'s classes") for n, p in enumerate(props, 1)]
    for v, what in lists:
        if not isinstance(v, list) or not all(isinstance(x, str) for x in v):
            sys.exit(f'inputs.json: {what} should be a list, like ["name"]')
    bad = [ln for g in [cfg["lines"]] + [p.get("lines") or {} for p in props] for ln in g if ln not in ACCOUNT_LINES]
    if bad:
        sys.exit(f"inputs.json: lines {bad} can't be set: use 2a, 2b, 3 to 14 and 17 (15 and 16 are reserved)")
    unknown = [k for k in cfg if k not in CONFIG_KEYS and not k.startswith("_")]
    unknown += [f"{k} (property {n})" for n, p in enumerate(props, 1) for k in p
                if k not in PROPERTY_KEYS and not k.startswith("_")]
    return [f"not used, no such setting: {', '.join(unknown)}"] if unknown else []


def matches(name: str, patterns) -> bool:
    return any(fnmatch.fnmatchcase(name, p) for p in patterns)


def in_class(cls: str, wanted: list, subclasses: bool) -> bool:
    return any(cls == w or (subclasses and cls.startswith(w + ":")) for w in wanted)


def compute(rows: list, cfg: dict) -> tuple[list, list, list, dict]:
    """Per property {line: whole dollars}, the detail rows, warnings, and the net of
    what was left out by class or account."""
    warn, detail, left_out = check_inputs(cfg), [], defaultdict(lambda: D0)
    props = cfg["properties"]
    subclasses = cfg.get("include_subclasses", True)
    line_of = cfg["lines"]  # line -> [account patterns]
    ignore_classes = cfg.get("ignore_classes") or []
    ignore = cfg.get("ignore_accounts") or []
    shared = cfg.get("allocate_by_rents") or []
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

    others: dict = {}
    shared_rows, unplaced = [], defaultdict(lambda: D0)
    rental_accts = [p for ln in ("2a", "2b") for p in line_of.get(ln, [])]
    for section, account, cls, amt in rows:
        if in_class(cls, ignore_classes, subclasses):
            left_out[f"class {cls} (ignore_classes)"] += net(section, amt)
            continue
        idx = [i for i, p in enumerate(props) if in_class(cls, p["classes"], subclasses)]
        if len(idx) > 1:
            sys.exit(f"class {cls} belongs to more than one property in inputs.json")
        if idx:
            ln = line_for(section, account)
            if ln is None:
                left_out[f"account {account} (ignore_accounts)"] += net(section, amt)
                continue
            sign = 1 if section in INCOME_SECTIONS else -1
            # income lines take income as +, expense lines take expenses as +
            val = amt if (ln in ("2a", "2b")) == (sign == 1) else -amt
            amounts[idx[0]][(ln, account)] += val
            note_guess(ln, account, val)
        elif in_class(cls, shared, subclasses):
            shared_rows.append((section, account, cls, amt))
        else:
            left_out[f"class {cls}"] += net(section, amt)
            others.setdefault(cls)
            if matches(account, rental_accts):
                unplaced[(cls, account)] += amt
    for (cls, account), amt in unplaced.items():
        warn.append(f"{account} {amt:,.2f} is in class '{cls}', which isn't a property: left out")
    if others:
        warn.append(f"classes not on the form: {', '.join(others)}. If one is a property or a shared cost, add it; "
                    "if not, ignore_classes stops this line")
    active = {cls for _, _, cls, _ in rows}
    for p in props:
        if not any(p["classes"]):
            warn.append(f"property {p['letter']} has no class: put SlowBooks' name for it under classes")
    for name in [c for p in props for c in p["classes"]] + shared:
        if name and not any(in_class(cls, [name], subclasses) for cls in active):
            warn.append(f"class '{name}' has nothing in SlowBooks' figures: check its spelling")

    # Shared costs, spread by each property's gross rents (line 2a)
    rents = [sum(v for (ln, _), v in a.items() if ln == "2a") for a in amounts]
    total_rent = sum(rents, D0)
    for section, account, cls, amt in shared_rows:
        ln = line_for(section, account)
        if ln is None:
            left_out[f"account {account} (ignore_accounts)"] += net(section, amt)
            continue
        if total_rent <= 0:
            left_out[f"class {cls} (no rents to spread it by)"] += net(section, amt)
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
            warn.append(f"'{account}' {amt:,.2f} matches no line in inputs.json: put on {ln} ({what})")

    results, missing = [], defaultdict(list)
    for i, p in enumerate(props):
        L = defaultdict(lambda: D0)
        for (ln, account), v in amounts[i].items():
            L[ln] += v
            detail.append((p["letter"], ln, account, v))
        if p.get("depreciation") not in (None, ""):
            v = number(p["depreciation"], f"property {p['letter']}'s depreciation")
            L["14"] += v
            detail.append((p["letter"], "14", "(inputs: depreciation)", v))
        for ln, v in (p.get("lines") or {}).items():  # per-property overrides
            v = number(v, f"property {p['letter']}'s line {ln}")
            detail.append((p["letter"], ln, f"(inputs: replaces the {L[ln]:,.2f} above)", v))
            L[ln] = v
        # whole dollars per box; totals from the rounded boxes so each column foots
        W = {ln: formfill.whole_dollars(L[ln]) for ln in ["2a", "2b"] + EXPENSE_LINES}
        W["2c"] = W["2a"] + W["2b"]
        W["18"] = sum(W[ln] for ln in EXPENSE_LINES)
        W["19"] = W["2c"] - W["18"]
        for ln in EXPENSE_LINES + ["2a", "2b"]:
            if W[ln] < 0:
                warn.append(f"property {p['letter']} line {ln} is negative ({W[ln]}): check its accounts")
        if p.get("depreciation") in (None, "") and "14" not in (p.get("lines") or {}):
            missing["depreciation (line 14; the books usually don't carry it)"].append(p["letter"])
        for k in ("address", "type", "fair_rental_days"):
            if p.get(k) in (None, ""):
                missing[k].append(p["letter"])
        results.append(W)
    for k, letters in missing.items():
        warn.append(f"{k} not in inputs.json for properties {', '.join(letters)}")
    return results, detail, warn, dict(left_out)


# ---------------------------------------------------------------- filling
def two_lines(address: str) -> str:
    """The address box has two lines: street, then city/state/ZIP. Break at
    the first comma unless inputs.json already has a line break."""
    if "\n" in address or "," not in address:
        return address
    street, rest = address.split(",", 1)
    return street.strip() + "\n" + rest.strip()


def text(v) -> str:
    return "" if v is None else str(v)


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
        vals[row["a"]] = two_lines(p.get("address") or "")
        vals[row["b"]] = text(p.get("type"))
        vals[row["c"]] = text(p.get("other_code"))
        vals[row["d"]] = text(p.get("fair_rental_days"))
        vals[row["e"]] = text(p.get("personal_use_days"))
        if pg == "p2":
            vals[m["p2"]["letters"][j]] = p["letter"]
            vals[m["p2"]["head"][j]] = p["letter"]
        for ln in LINES:
            if W[ln] != 0 or ln in ("2c", "18", "19"):
                vals[m[pg]["cells"][ln][j]] = formfill.fmt_whole(W[ln])
    p1 = m["p1"]
    s = sets[0]
    s[p1["name"]] = text(cfg.get("name"))
    s[p1["ein"]] = text(cfg.get("ein"))
    t20a = sum(W["2c"] for W in results)
    t20b = sum(W["18"] for W in results)
    l21, l22a = (formfill.whole_dollars(number(cfg.get(k), k)) for k in ("line21", "line22a"))
    s[p1["20a"]] = formfill.fmt_whole(t20a)
    s[p1["20b"]] = formfill.fmt_whole(t20b)  # printed inside ( ) on the form
    if l21:
        s[p1["21"]] = formfill.fmt_whole(l21)
    if l22a:
        s[p1["22a"]] = formfill.fmt_whole(l22a)
    for (fn, fe), item in zip(p1["22b"], cfg.get("line22b") or []):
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

