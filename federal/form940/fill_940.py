"""The 940's box map and arithmetic (IRS Form 940 for 2026).

form940.py is the command to run. work_out() turns SlowBooks' figures and your inputs
file into lines, each with where it came from; build_values() puts them in the form's
boxes.
"""
from decimal import ROUND_HALF_UP, Decimal

import inputs
from inputs import InputError, dollars_cents, money

YEAR = 2026  # the form this map was made for: its year is on it, and the boxes may move
P1, P2, P3 = (f"topmostSubform[0].Page{n}[0]." for n in (1, 2, 3))
HDR = P1 + "EntityArea[0]."
D0, CENT = Decimal("0"), Decimal("0.01")
BASE = Decimal("7000")  # FUTA is on each employee's first $7,000
RATE, CREDIT = Decimal("0.006"), Decimal("0.054")
CREDIT_REDUCTION = {2026: {"CA"}}  # states whose employers owe more, by year

# line -> (dollars field, cents field)
AMOUNT_FIELDS = {k: (f"{P1}f1_{n}[0]", f"{P1}f1_{n + 1}[0]") for k, n in {
    "3": 14, "4": 16, "5": 18, "6": 20, "7": 22, "8": 24, "9": 26, "10": 28, "11": 30, "12": 32,
    "13": 34, "14": 36, "15a": 38}.items()}
AMOUNT_FIELDS.update({k: (f"{P2}f2_{n}[0]", f"{P2}f2_{n + 1}[0]") for k, n in {
    "16a": 4, "16b": 6, "16c": 8, "16d": 10, "17": 12}.items()})
VOUCHER_AMOUNT = (P3 + "f3_3[0]", P3 + "f3_4[0]")
TEXT = {
    "ein2": [HDR + "f1_1[0]", P2 + "f2_2[0]", P3 + "Line1ReadOrder[0].f3_1[0]"],
    "ein7": [HDR + "f1_2[0]", P2 + "f2_3[0]", P3 + "Line1ReadOrder[0].f3_2[0]"],
    "name": [HDR + "f1_3[0]", P2 + "f2_1[0]"], "trade_name": [HDR + "f1_4[0]"],
    "address": [HDR + "f1_5[0]"], "city": [HDR + "f1_6[0]"], "state": [HDR + "f1_7[0]"], "zip": [HDR + "f1_8[0]"],
    "1a_1": [P1 + "f1_12[0]"], "1a_2": [P1 + "f1_13[0]"],
    "designee_name": [P2 + "f2_14[0]"], "designee_phone": [P2 + "f2_15[0]"], "designee_pin": [P2 + "f2_16[0]"],
    "signer_name": [P2 + "f2_17[0]"], "signer_title": [P2 + "f2_18[0]"], "signer_phone": [P2 + "f2_19[0]"],
    "v_name": [P3 + "f3_5[0]"], "v_address": [P3 + "f3_6[0]"], "v_citystzip": [P3 + "f3_7[0]"],
}
RETURN_TYPES = ("amended", "successor", "no_payments", "final")
EXEMPT = ("fringe", "group_life", "retirement", "dependent_care", "other")  # boxes 4a to 4e
CHECKS = {
    **{k: (f"{P1}TypeReturn[0].c1_{i}[0]", f"/Report{i}") for i, k in enumerate(RETURN_TYPES, 1)},
    "1b": (P1 + "c1_6[0]", "/1"), "2": (P1 + "c1_7[0]", "/1"),
    "fringe": (P1 + "Checkboxes4a-b[0].c1_8[0]", "/1"), "group_life": (P1 + "Checkboxes4a-b[0].c1_9[0]", "/1"),
    "retirement": (P1 + "Checkboxes4c-d[0].c1_10[0]", "/1"),
    "dependent_care": (P1 + "Checkboxes4c-d[0].c1_11[0]", "/1"), "other": (P1 + "c1_12[0]", "/1"),
    "apply": (P1 + "c1_13[0]", "/1"), "refund": (P1 + "c1_13[1]", "/2"),
    "designee_yes": (P2 + "c2_1[0]", "/1"), "designee_no": (P2 + "c2_1[1]", "/2"),
}

GROUPS = {"signer": {"name", "title", "phone"}, "designee": {"name", "phone", "pin"},
          "company": {"name", "address", "address2", "city", "state", "zip", "phone", "ein"},
          "state_unemployment": {"states", "covers", "paid_on_time", "paid_late", "rates"}}
CHOICES = {"overpayment": ("apply", "refund")}
COVERS = ("all", "some", "none")
LINE_KEYS = {"3", "4", "5", "10", "11", "16a", "16b", "16c"}
WORKED_OUT = set(AMOUNT_FIELDS) - LINE_KEYS
STARTER = {
    "deposits": "", "overpayment": "", "trade_name": "",
    "state_unemployment": {"states": [], "covers": "", "paid_on_time": "", "paid_late": "", "rates": []},
    "exempt": [], "return_type": [],
    "company": dict.fromkeys(("name", "address", "address2", "city", "state", "zip", "phone", "ein"), ""),
    "signer": dict.fromkeys(("name", "title", "phone"), ""),
    "designee": dict.fromkeys(("name", "phone", "pin"), ""),
    "lines": {},
}
# Not carried to the next year. A designee's permission is for one year's form.
THIS_YEAR = ("deposits", "overpayment", "exempt", "return_type", "designee", "lines")


def cents(v: Decimal) -> Decimal:
    return v.quantize(CENT, rounding=ROUND_HALF_UP)


def words(v, what: str, allowed=None) -> list[str]:
    v = [v] if isinstance(v, str) else v or []
    if not isinstance(v, list) or any(not isinstance(x, str) for x in v):
        raise InputError(f"{what} in the inputs file should be a list, like [\"...\"]")
    v = [x.strip() for x in v if x.strip()]
    if allowed and (bad := [x for x in v if x not in allowed]):
        raise InputError(f"{what} in the inputs file has {bad[0]!r}: use any of {', '.join(allowed)}")
    return v


def tidy(inp: dict) -> dict:
    inp = inputs.tidy(inp, ("lines", *GROUPS), CHOICES)
    su = inp.get("state_unemployment", {})
    if su.get("covers", "all") not in COVERS:
        raise InputError(f"covers under state_unemployment is {su['covers']!r}: use one of {', '.join(COVERS)}")
    return inp


def unused_inputs(inp: dict) -> list[str]:
    out = [f"'{k}' in the inputs file isn't a setting this script knows: ignored" for k in inp if k not in STARTER]
    for g, known in GROUPS.items():
        out += [f"'{k}' under {g} in the inputs file isn't a setting this script knows: ignored"
                for k in inp.get(g, {}) if k not in known]
    for k in inp.get("lines", {}):
        if k in WORKED_OUT:
            out.append(f"line {k} in the inputs file is ignored: it is always worked out"
                       + (" (set 'deposits' instead)" if k == "13" else ""))
        elif k not in LINE_KEYS:
            out.append(f"'{k}' under lines in the inputs file isn't a line this script fills: ignored "
                       f"(it knows {', '.join(sorted(LINE_KEYS))})")
    return out


def rate(v) -> Decimal:
    """A state's rate as typed: "0.01" or "1%"."""
    text = str(v).strip()
    r = money(text.rstrip("%"), "a rate under state_unemployment") / (100 if text.endswith("%") else 1)
    if not 0 <= r < Decimal("0.3"):
        raise InputError(f"a rate under state_unemployment is {v}: write 1% as \"1%\" or \"0.01\"")
    return r


def line_10(taxable: Decimal, su: dict) -> tuple[Decimal, list[tuple[str, Decimal]]]:
    """The instructions' Worksheet for line 10: what's owed because some wages weren't
    covered by state unemployment tax, or some of it was paid late."""
    if "paid_on_time" not in su:
        raise InputError("state_unemployment needs paid_on_time (and rates) to work out line 10: see the README")
    rows = su.get("rates") or []
    if not isinstance(rows, list) or any(not isinstance(r, dict) or {"rate", "wages"} - set(r) for r in rows):
        raise InputError('rates under state_unemployment should look like [{"rate": "1%", "wages": "20000"}]')
    steps = [("1", taxable * CREDIT), ("2", money(su["paid_on_time"], "paid_on_time"))]
    if steps[1][1] >= steps[0][1]:
        return D0, steps
    more = sum((max(CREDIT - rate(r["rate"]), D0) * money(r["wages"], "wages under rates") for r in rows), D0)
    most, four = steps[0][1], steps[1][1] + more
    steps += [("3", more), ("4", four)]
    if four >= most:
        return D0, steps
    late = money(su.get("paid_late", "0"), "paid_late")
    five = min(most - four, late) * Decimal("0.9")
    steps += [("5d", five), ("6", four + five), ("7", max(most - four - five, D0))]
    return cents(steps[-1][1]), steps


def work_out(data: dict, inp: dict) -> dict:
    """lines and src: each line and where it came from. Also the boxes to tick, what to
    look at (warn), and the line 10 worksheet if it was needed. inp: from tidy()."""
    form, year = data["form"], int(data["form"]["year"])
    n = {k: Decimal(str(form[k])) for k in ("total_payments", "exempt_payments", "futa_taxable_wages", "total_futa_tax")}
    over = {k: money(v, f"line {k}") for k, v in inp.get("lines", {}).items() if k in LINE_KEYS}
    warn, L, src, ticks = unused_inputs(inp), {}, {}, set(words(inp.get("return_type"), "return_type", RETURN_TYPES))

    def put(k, v, where):
        """A line, unless the inputs file has its own."""
        L[k], src[k] = (over[k], f'inputs.json: lines "{k}" (without it: {v:,.2f})') if k in over else (v, where)

    # Part 1
    su = inp.get("state_unemployment", {})
    states = [s.upper() for s in words(su.get("states"), "states under state_unemployment")]
    if any(len(s) != 2 or not s.isalpha() for s in states):
        raise InputError("states under state_unemployment should be two letters each, like [\"ID\"]")
    covers = su.get("covers", "all")
    if not states and covers != "none":
        warn.append("states under state_unemployment not given: line 1 is blank, and it needs the state you pay "
                    "unemployment tax to")
    if len(states) > 1:
        ticks.add("1b")
        warn.append("more than one state: line 1b needs Schedule A (Form 940), which this script doesn't make")

    # Part 2. SlowBooks has lines 4 and 5 as one figure; the W-2s' Medicare wages tell them apart
    put("3", n["total_payments"], "SlowBooks: total_payments")
    split = data.get("split") or {}
    above = Decimal(str(split.get("over_base", 0)))
    agree = bool(split) and Decimal(str(split["taxable"])) == n["futa_taxable_wages"] and above <= n["exempt_payments"]
    if agree:
        put("5", above, "each W-2's Medicare wages over 7,000")
        put("4", n["exempt_payments"] - above, "SlowBooks: exempt_payments, less line 5")
    else:
        put("4", D0, "not known: see the checks")
        put("5", n["exempt_payments"] - L["4"], "SlowBooks: exempt_payments, less line 4")
        if n["exempt_payments"] and "4" not in over:
            warn.append(f"lines 4 and 5: SlowBooks has them as one figure, {n['exempt_payments']:,.2f}, and the W-2s "
                        "don't tell how it splits. It's all on line 5. If some was exempt for another reason "
                        "(health insurance through payroll, for one), set 4 under lines")
    why = words(inp.get("exempt"), "exempt", EXEMPT)
    if not why and "4" not in over:  # SlowBooks 2.34.0 on says which
        said = {b["box"]: b["amount"] for b in form.get("line_4_boxes") or []}
        why = [k for k, box in zip(EXEMPT, ("4a", "4b", "4c", "4d", "4e")) if Decimal(str(said.get(box) or 0))]
    if L["4"]:
        ticks |= set(why)
        if not why:
            warn.append(f"line 4 has {L['4']:,.2f}: say what it was under exempt, to tick 4a to 4e. Use any of "
                        f"{', '.join(EXEMPT)}")
    elif why:
        warn.append("exempt is ignored: nothing is on line 4")
    L["6"], src["6"] = L["4"] + L["5"], "line 4 + line 5"
    L["7"], src["7"] = L["3"] - L["6"], "line 3 - line 6"
    if L["7"] != n["futa_taxable_wages"]:
        warn.append(f"line 7 is {L['7']:,.2f} but SlowBooks' taxable wages are {n['futa_taxable_wages']:,.2f}")
    if min(L.values()) < 0:
        warn.append("a line in Part 2 is negative: check lines 3 to 7")
    L["8"], src["8"] = cents(L["7"] * RATE), "line 7 x 0.006"
    if abs(L["8"] - n["total_futa_tax"]) > Decimal("0.05") * max(int(form["num_stubs"]), 1):
        warn.append(f"line 8 is {L['8']:,.2f} but the paychecks' FUTA tax adds to {n['total_futa_tax']:,.2f}: more than "
                    "rounding")

    # Part 3
    steps, reduced = [], D0
    if covers == "none":
        L["9"], src["9"] = cents(L["7"] * CREDIT), "line 7 x 0.054: state_unemployment covers none of the wages"
    elif covers == "some" or money(su.get("paid_late", "0"), "paid_late"):
        ten, steps = line_10(L["7"], su)
        put("10", ten, "the line 10 worksheet below")
    elif "10" in over:
        put("10", D0, "")
    if "covers" not in su:
        warn.append("covers under state_unemployment not given: taken as \"all\", every wage on line 7 covered by state "
                    "unemployment tax, and all of it paid by this form's due date. If your state leaves anyone out "
                    "(company officers, in some), you owe more: see the README")
    if covers != "none":
        reduced = Decimal(str(form.get("credit_reduction") or 0))
        owing = CREDIT_REDUCTION.get(year, set()) & {*states, *([form["credit_reduction_state"]] if reduced else [])}
        if reduced or "11" in over:
            put("11", reduced, f"SlowBooks: credit_reduction, all wages taken as {form.get('credit_reduction_state')}")
        if owing or L.get("11"):
            ticks.add("2")
            warn.append(f"{', '.join(sorted(owing)) or 'line 11'}: a credit reduction state needs Schedule A (Form 940), "
                        "which this script doesn't make. Fill it in, and check line 11 against it")
    elif "10" in over or "11" in over:
        warn.append("lines 10 and 11 are ignored: they don't go with line 9")

    # Part 4
    L["12"], src["12"] = sum((L.get(k, D0) for k in ("8", "9", "10", "11")), D0), "lines 8 + 9 + 10 + 11"
    L["13"] = money(inp.get("deposits", "0"), "deposits")
    src["13"] = "inputs.json: deposits" if "deposits" in inp else "not given: taken as zero"
    if "deposits" not in inp:
        warn.append("line 13 (deposits) not given: line 14 shows all of line 12 as due")
    L["14"], src["14"] = max(L["12"] - L["13"], D0), "line 12 - line 13, if more than zero"
    L["15a"], src["15a"] = max(L["13"] - L["12"], D0), "line 13 - line 12, if more than zero"
    if L["15a"]:
        ticks.add(inp.get("overpayment", "apply"))
    if 0 < L["14"] < 1:
        warn.append("line 14 is under $1: you don't have to pay it")
    if L["14"] > 500:
        warn.append("line 14 is over $500: it has to be deposited electronically, not paid with the form")

    # Part 5, only over $500. The fourth quarter is what's left, as the instructions say
    if L["12"] > 500:
        times = 10 if covers == "none" else 1  # 6.0% instead of 0.6%
        for k, q in zip(("16a", "16b", "16c"), data["quarters"]):
            put(k, Decimal(str(q)) * times, "SlowBooks: the quarter's FUTA tax" + (" x 10, for 6.0%" if times > 1 else ""))
        L["16d"], src["16d"] = L["12"] - L["16a"] - L["16b"] - L["16c"], "line 17 less the other three"
        L["17"], src["17"] = L["12"], "line 12"
        want = Decimal(str(data["quarters"][3])) * times + L.get("10", D0) + L.get("11", D0)
        if abs(L["16d"] - want) > 1:
            warn.append(f"line 16d is {L['16d']:,.2f}, but SlowBooks' fourth quarter makes it {want:,.2f}: check 16a to 16c")
        if L.get("10"):
            warn.append("lines 16a to 16c are at 0.6%. Wages your state doesn't cover owe 6.0% in the quarter they were "
                        "paid: set 16a, 16b and 16c under lines if that's why line 10 has an amount")
    elif {"16a", "16b", "16c"} & set(over):
        warn.append("lines 16a to 16c are ignored: Part 5 is only for a line 12 over $500")
    return {"lines": L, "src": src, "ticks": ticks, "warn": warn, "steps": steps, "states": states}


def build_values(data: dict, inp: dict) -> tuple[dict, dict]:
    """The form's boxes, and what work_out() said."""
    inp = tidy(inp)
    w = work_out(data, inp)
    L, ticks, warn, co = w["lines"], w["ticks"], w["warn"], inp.get("company", {})
    signer, designee = inp.get("signer", {}), inp.get("designee")
    vals: dict[str, str] = {}
    for k, v in L.items():
        if v:  # the IRS wants a line that's zero left blank
            vals.update(zip(AMOUNT_FIELDS[k], dollars_cents(v)))
    ein = "".join(ch for ch in str(co.get("ein") or "") if ch.isdigit())
    if len(ein) != 9:
        warn.append("company EIN is not 9 digits: EIN left blank")
        ein = ""
    if missing := [k for k in ("name", "address", "city", "state", "zip") if not co.get(k)]:
        warn.append(f"company {', '.join(missing)} not given: left blank")
    street = " ".join(str(co[k]) for k in ("address", "address2") if co.get(k))
    one = w["states"][0] if len(w["states"]) == 1 else ""
    text = {"ein2": ein[:2], "ein7": ein[2:], "name": co.get("name"), "trade_name": inp.get("trade_name"),
            "address": street, "city": co.get("city"), "state": co.get("state"), "zip": co.get("zip"),
            "1a_1": one[:1], "1a_2": one[1:], "signer_name": signer.get("name"), "signer_title": signer.get("title"),
            "signer_phone": signer.get("phone", co.get("phone"))}
    ticks.add("designee_yes" if designee else "designee_no")
    if designee:
        text.update({f"designee_{k}": str(designee.get(k, "")) for k in ("name", "phone", "pin")})
    if voucher := 1 <= L["14"] <= 500:  # only for paying by check
        vals.update(zip(VOUCHER_AMOUNT, dollars_cents(L["14"])))
        text.update(v_name=co.get("name"), v_address=street,
                    v_citystzip=" ".join(str(co[k]) for k in ("city", "state", "zip") if co.get(k)))
    for key, fields in TEXT.items():
        if text.get(key):
            vals.update({f: str(text[key]) for f in fields if voucher or not f.startswith(P3)})
    vals.update(CHECKS[k] for k in ticks)
    return vals, w


def summary(L: dict) -> str:
    end = f"overpaid {L['15a']:,.2f}" if L["15a"] else f"balance due {L['14']:,.2f}"
    return f"line 12 {L['12']:,.2f}, deposits {L['13']:,.2f}, {end}"


# --labels: what to call each text box in the inputs file. "++" is worked out.
TEXT_LABELS = {
    "ein7": "ein", "name": "company.name", "trade_name": "trade_name", "address": "company.address (and address2)",
    "city": "company.city", "state": "state", "zip": "zip",
    "designee_name": "designee.name", "designee_phone": "designee.phone", "designee_pin": "pin",
    "signer_name": "signer.name", "signer_title": "signer.title", "signer_phone": "signer.phone",
    "v_name": "++", "v_address": "++", "v_citystzip": "++",
}


def labels() -> dict:
    """For filling in the form: each box shows what to call it in the inputs file."""
    vals = {}
    for k, (fd, fc) in {**AMOUNT_FIELDS, "V": VOUCHER_AMOUNT}.items():
        vals[fd], vals[fc] = ("deposits", "$$") if k == "13" else (f"{k} $$", "$$") if k in LINE_KEYS else ("++", "++")
    for key, label in TEXT_LABELS.items():
        vals.update({f: label for f in TEXT[key]})
    vals.update(CHECKS.values())
    return vals
