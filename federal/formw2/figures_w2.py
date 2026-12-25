"""The W-2s' figures: what SlowBooks says, with inputs.json on top, and what's wrong
with them.

figures() returns (company, people, problems, notes). A problem stops the wage file
from being written; a note is something to look at.
"""
import re
from decimal import Decimal, InvalidOperation

import efw2

D0 = Decimal("0")
CENT = Decimal("0.01")
WAGE_BASE = {2026: Decimal("184500")}  # Social Security: the most box 3 + box 7 can be

FROM_SLOWBOOKS = {"1": "box1_federal_wages", "2": "box2_federal_tax_withheld", "3": "box3_ss_wages",
                  "4": "box4_ss_tax_withheld", "5": "box5_medicare_wages", "6": "box6_medicare_tax_withheld"}
BOXES = [*efw2.RW, *efw2.RO]
FLAGS = ("retirement", "statutory", "sick_pay")
PERSON = ("first", "middle", "last", "suffix", "address", "address2", "city", "state", "zip")
WIDTHS = {"first": 15, "middle": 15, "last": 20, "suffix": 4, "address": 22, "address2": 22, "city": 22}
# The company as this script uses it, and where each part is in inputs.json
COMPANY = {"company": ("name", "address", "address2", "city", "state", "zip", "ein"),
           "contact": ("name", "phone", "extension", "email")}
# No income tax on wages, so nothing to file there with W-2s
NO_TAX = {"AK", "FL", "NV", "NH", "SD", "TN", "TX", "WA", "WY"}
SETTINGS = ("bso_user_id", "employer_pin", "kind_of_employer", "employment_code", "closing", "resubmission_wfid")
KINDS, EMPLOYMENT = set("FSTYN"), set("AHMQXFR")

STARTER = {
    "bso_user_id": "",
    "company": {"name": "", "address": "", "address2": "", "city": "", "state": "", "zip": "", "ein": ""},
    "contact": {"name": "", "phone": "", "email": ""},
    "kind_of_employer": "N",
    "states": {},
    "employees": {},
}


class InputError(ValueError):
    pass


def money(v, what: str) -> Decimal:
    try:
        d = Decimal(str(v).replace(",", "").replace("$", "").strip())
        if not d.is_finite():
            raise InvalidOperation
    except InvalidOperation:
        raise InputError(f"{what}: {v!r} isn't an amount") from None
    if d < 0 or d != d.quantize(CENT):
        raise InputError(f"{what}: {v} should be dollars and cents, not negative")
    return d.quantize(CENT)


def group(inp: dict, name: str) -> dict:
    g = inp.get(name) or {}
    if not isinstance(g, dict):
        raise InputError(f"'{name}' must be a group: \"{name}\": {{ ... }}")
    return g


def company_of(inp: dict, states: dict) -> dict:
    co, contact = group(inp, "company"), group(inp, "contact")
    c = {k: str(co.get(k) or "").strip() for k in COMPANY["company"]}
    c.update({k: str(contact.get(k) or "").strip() for k in COMPANY["contact"][1:]})
    c["contact"] = str(contact.get("name") or "").strip()
    c.update({k: str(inp.get(k) or "").strip() for k in ("bso_user_id", "employer_pin", "resubmission_wfid")})
    c["kind"] = str(inp.get("kind_of_employer") or "N").strip().upper()
    c["employment"] = str(inp.get("employment_code") or "R").strip().upper()
    c["closing"] = inp.get("closing") is True
    c["states"] = {k.upper(): {a: "" if b is None else str(b).strip() for a, b in group(inp["states"], k).items()}
                   for k in group(inp, "states")}
    for st, s in c["states"].items():
        if st in states:
            for k in states[st].NEEDS:
                s.setdefault(k, "")
            states[st].clean(s)
    return c


def one_state(w2: dict) -> bool:
    """Whether the W-2 has one state's wages. SlowBooks doesn't say which state then."""
    return not w2.get("states") and bool(Decimal(str(w2["box16_state_wages"])) or Decimal(str(w2["box17_state_income_tax"])))


def person_of(w2: dict, mine: dict, notes: list[str], paid_in: list[str] | None, home: str) -> dict:
    """One employee: SlowBooks' W-2, then what inputs.json says instead. paid_in: the
    states their paychecks were in, or None if SlowBooks wasn't asked. home: the company's state."""
    b = w2["employee"] or {}
    who = b.get("name") or f"employee {w2['employee_id']}"
    e = {"id": str(w2["employee_id"]), "who": who, "last4": b.get("ssn_last_four") or "",
         "first": b.get("first_name"), "middle": "", "last": b.get("last_name"), "suffix": "",
         "address": b.get("address1"), "address2": b.get("address2"), "city": b.get("city"),
         "state": b.get("state"), "zip": b.get("zip")}
    e.update({k: v for k, v in mine.items() if k in PERSON and v})
    e = {k: str(v or "").strip() for k, v in e.items()}

    e["box"] = {box: Decimal(str(w2[k])).quantize(CENT) for box, k in FROM_SLOWBOOKS.items()}
    for line in w2.get("box12") or []:
        e["box"]["12" + line["code"]] = Decimal(str(line["amount"]))
    e["retirement"], e["statutory"], e["sick_pay"] = bool(w2.get("box13_retirement_plan")), False, False
    e["14a"] = {x["label"]: Decimal(str(x["amount"])) for x in w2.get("box14") or []}
    if w2.get("box14_local_services_tax"):
        e["14a"]["LST"] = Decimal(str(w2["box14_local_services_tax"]))
    e["14b"], e["changed"] = [], []
    if w2.get("states"):
        e["states"] = [{"state": s["state"], "wages": Decimal(str(s["box16_state_wages"])),
                        "tax": Decimal(str(s["box17_state_income_tax"]))} for s in w2["states"]]
    else:
        # Their work state today may not be the one they were paid in
        now, said = (b.get("work_state") or "").upper(), str(mine.get("work_state") or "").strip().upper()
        known = paid_in is not None and len(paid_in) == 1
        st = said or (paid_in[0] if known else now)
        e["unsure"] = one_state(w2) and not said and not known and (paid_in is not None or not st or st != home)
        one = {"state": st, "wages": Decimal(str(w2["box16_state_wages"])),
               "tax": Decimal(str(w2["box17_state_income_tax"]))}
        e["states"] = [one] if one_state(w2) else []
    e["local"] = [{"wages": Decimal(str(x["box18_local_wages"])), "tax": Decimal(str(x["box19_local_income_tax"])),
                   "name": x["box20_locality"]} for x in w2.get("localities") or []]

    boxes = mine.get("boxes") or {}
    if not isinstance(boxes, dict):
        raise InputError(f"boxes for {who} must be a group")
    for k, v in boxes.items():
        k = str(k).strip()
        if v is None or v == "" or v == {} or v == []:
            continue
        k = k if k.lower() in FLAGS or k in ("14a", "14b") else k.upper()
        state = re.fullmatch(r"([A-Z]{2})(16|17)", k)
        if k in BOXES:
            e["box"][k] = money(v, f"box {k} for {who}")
        elif k.lower() in FLAGS:
            e[k.lower()] = v is True
        elif k == "14a" and isinstance(v, dict):
            e["14a"].update({a: money(x, f"box 14a {a} for {who}") for a, x in v.items()})
        elif k == "14b":
            e["14b"] = [str(x).strip() for x in (v if isinstance(v, list) else [v])]
        elif state:
            line = next((s for s in e["states"] if s["state"] == state[1]), None)
            if not line:
                line = {"state": state[1], "wages": D0, "tax": D0}
                e["states"].append(line)
            line["wages" if state[2] == "16" else "tax"] = money(v, f"box {k} for {who}")
        else:
            notes.append(f"{who}: '{k}' under boxes isn't a box this script fills: ignored")
            continue
        e["changed"].append(k)
    if mine.get("who") and mine["who"] != who:
        raise InputError(f"employee {e['id']} is {who} in SlowBooks but {mine['who']} in the inputs file: "
                         "check that the entries are under the right person")
    notes += [f"{who}: '{k}' isn't a setting this script knows: ignored"
              for k in mine if k not in PERSON and k not in ("who", "boxes", "work_state")]
    return e


def check_company(c: dict) -> list[str]:
    out = []
    if missing := [k for k in ("name", "address", "city", "state", "zip") if not c[k]]:
        out.append(f"company {', '.join(missing)}: missing")
    ein = efw2.digits(c["ein"])
    if len(ein) != 9 or ein[:2] in efw2.BAD_EIN:
        out.append("company ein: it's 9 digits, and some first pairs don't exist")
    if not re.fullmatch(r"[A-Za-z0-9]{8}", c["bso_user_id"]):
        out.append("bso_user_id: your 8-character User ID from SSA's Business Services Online")
    if not c["contact"]:
        out.append("contact name is missing")
    if len(efw2.digits(c["phone"])) != 10:
        out.append("contact phone: 10 digits")
    if len(c["email"]) > 40 or ".." in c["email"] or not re.fullmatch(
            r"[^\s@.]+(\.[^\s@.]+)*@[A-Za-z0-9]+(-+[A-Za-z0-9]+)*(\.[A-Za-z0-9]+(-+[A-Za-z0-9]+)*)+", c["email"]):
        out.append("contact email: SSA writes to it when a file has a problem (40 characters at most)")
    if c["kind"] not in KINDS:
        out.append("kind_of_employer: N (none of these), T, S, Y or F, as on the W-3")
    if c["employment"] not in EMPLOYMENT - {"H", "X", "Q"}:
        out.append("employment_code: R (Form 941), F (Form 944), A (Form 943) or M; others aren't handled here")
    if c["employer_pin"] and not good_pin(c["employer_pin"]):
        out.append("employer_pin: it looks like S-123456-6; the last digit doesn't check")
    if c["resubmission_wfid"] and len(c["resubmission_wfid"]) != 6:
        out.append("resubmission_wfid: the 6 characters on SSA's notice")
    for k, width in (("name", 57), ("contact", 27), ("address", 22), ("address2", 22), ("city", 22)):
        if len(efw2.plain(c[k], "-'&#/")) > width:
            out.append(f"{'contact name' if k == 'contact' else 'company ' + k} is longer than {width} characters: "
                       "shorten it")
    return out + bad_place(c, "company")


def good_pin(pin: str) -> bool:
    m = re.fullmatch(r"S-(\d{6})-(\d)", pin)
    if not m:
        return False
    twice = [sum(divmod(int(d) * 2, 10)) for d in m[1][1::2]]
    return (sum(twice) + sum(map(int, m[1][0::2])) + int(m[2])) % 10 == 0


def bad_place(p: dict, whose: str) -> list[str]:
    out = []
    if p["state"] and not re.fullmatch(r"[A-Za-z]{2}", p["state"]):
        out.append(f"{whose}: state should be two letters (addresses outside the US aren't handled here)")
    if p["zip"] and len(efw2.digits(p["zip"])) not in (5, 9):
        out.append(f"{whose}: ZIP should be 5 or 9 digits")
    return out


def check_person(e: dict, year: int) -> tuple[list[str], list[str]]:
    b, who, bad, look = lambda k: e["box"].get(k, D0), e["who"], [], []
    if missing := [k for k in ("first", "last", "address", "city", "state", "zip") if not e[k]]:
        bad.append(f"{who}: {', '.join(missing)} missing in SlowBooks")
    bad += bad_place(e, who)
    for k, width in WIDTHS.items():
        n = len(efw2.plain(e[k], "-'#/"))
        if n > width and k in ("first", "middle", "last"):
            look.append(f"{who}: the {k} name is cut to {width} characters in the wage file")
        elif n > width:
            bad.append(f"{who}: {k} is {n} characters and the wage file has room for {width}: "
                       "shorten it under employees in inputs.json")
    # what SSA rejects a file for
    if b("5") < b("3") + b("7"):
        bad.append(f"{who}: Medicare wages (box 5) are less than Social Security wages and tips (boxes 3 and 7)")
    if b("4") and not b("3") + b("7"):
        bad.append(f"{who}: Social Security tax (box 4) with no wages (box 3)")
    if b("6") and not b("5"):
        bad.append(f"{who}: Medicare tax (box 6) with no wages (box 5)")
    if b("12TP") and not e["14b"]:
        bad.append(f"{who}: cash tips (12TP) need an occupation code (14b)")
    if any(not re.fullmatch(r"\d{3}", x) for x in e["14b"]) or len(e["14b"]) > 2:
        bad.append(f"{who}: 14b is one or two 3-digit codes")
    base = WAGE_BASE.get(year)
    if base and b("3") + b("7") > base:
        bad.append(f"{who}: boxes 3 and 7 add to more than {base}, the most for {year}")
    # arithmetic: each paycheck's tax is rounded, so allow a little
    due = (b("3") + b("7")) * Decimal("0.062")
    if abs(b("4") - due) > Decimal("0.50"):
        look.append(f"{who}: box 4 is {b('4')}; 6.2% of box 3 is {due.quantize(CENT)}")
    due = b("5") * Decimal("0.0145") + max(b("5") - 200000, D0) * Decimal("0.009")
    if abs(b("6") - due) > Decimal("0.50"):
        look.append(f"{who}: box 6 is {b('6')}; box 5 makes it {due.quantize(CENT)}")
    if e.get("unsure"):
        now = f"{e['states'][0]['state']} is their work state now" if e["states"][0]["state"] else "they have no work state now"
        bad.append(f"{who}: which state were they paid in? SlowBooks doesn't say, and {now}. "
                   "Put work_state under employees in inputs.json, like \"work_state\": \"ID\"")
        e["states"] = [s for s in e["states"] if s["state"]]
    elif b("1") and not e["states"]:
        look.append(f"{who}: no state wages (boxes 15 to 17). Is their work state set in SlowBooks?")
    if any(not re.fullmatch("[A-Z]{2}", s["state"]) for s in e["states"]):
        bad.append(f"{who}: work_state should be two letters")
    return bad, look


def figures(data: dict, inp: dict, states: dict) -> tuple[dict, list[dict], list[str], list[str]]:
    """data: slowbooks.json. inp: inputs.json. states: the state modules, by state."""
    year, notes = int(data["year"]), []
    notes += [f"'{k}' in the inputs file isn't a setting this script knows: ignored"
              for k in inp if k not in (*STARTER, *SETTINGS)]
    for g, known in COMPANY.items():
        notes += [f"'{k}' under {g} isn't a setting this script knows: ignored" for k in group(inp, g) if k not in known]
    c, entries = company_of(inp, states), group(inp, "employees")
    paid_in = data.get("paid_in") or {}
    people = [person_of(w, group(entries, str(w["employee_id"])), notes, paid_in.get(str(w["employee_id"])),
                        c["state"].upper()) for w in data["w2"]]
    notes += [f"employee {k} in the inputs file has no W-2 in SlowBooks for {year}: ignored"
              for k in entries if k not in {e["id"] for e in people}]
    problems = check_company(c)
    if not people:
        problems.append(f"SlowBooks has no W-2s for {year}")
    if year not in efw2.YEARS:
        problems.append(f"the wage file's layout here is for {', '.join(map(str, sorted(efw2.YEARS)))}, not {year}: "
                        "SSA changes it every year")
    for e in people:
        bad, look = check_person(e, year)
        problems += bad
        notes += look

    for box, k in FROM_SLOWBOOKS.items():  # SlowBooks against itself, before any changes
        added, w3 = sum((Decimal(str(w[k])) for w in data["w2"]), D0), Decimal(str(data["w3"][k]))
        if added != w3:
            problems.append(f"box {box}: SlowBooks' W-2s add to {added} but its W-3 says {w3}: read it again")
    for name, box, k in (("federal tax", "2", "federal_income_tax_withheld"),
                         ("Social Security wages", "3", "social_security_wages"),
                         ("Medicare wages", "5", "medicare_wages")):
        quarters = sum((Decimal(str(q[k])) for q in data["quarters"]), D0)
        here = total(people, box) + (total(people, "7") if box == "3" else D0)
        if here != quarters:
            notes.append(f"{name}: the W-2s add to {here}; SlowBooks' four 941s add to {quarters}. "
                         "The IRS and SSA compare the two")
    used = {s["state"] for e in people for s in e["states"]}
    for st in sorted(used):
        if st in states and st in c["states"]:
            bad = states[st].problems(c["states"][st])
            problems += bad
            notes += [] if bad else states[st].notes(c, people)
            if not states[st].TESTED:
                notes.append(f"{states[st].NAME}'s records are untested: no file with them has been through "
                             f"{states[st].UPLOAD} yet. Upload early, and look at what it says")
        elif st in states:
            notes.append(f"{st} wages, but no {st} group under states in the inputs file: the wage file won't "
                         f"have {st}'s records")
        elif st in NO_TAX:
            if taken := sum((s["tax"] for e in people for s in e["states"] if s["state"] == st), D0):
                notes.append(f"{st} has no income tax on wages, but {taken:,.2f} was withheld for it")
        else:
            notes.append(f"{st} wages: this script has no {st} records, so file {st} another way "
                         "(or add them: see states/README.md)")
    return c, people, problems, notes


def total(people: list[dict], box: str) -> Decimal:
    return sum((e["box"].get(box, D0) for e in people), D0)


def bad_ssn(ssn: str, last4: str, seen) -> str | None:
    """Why this can't be the employee's number, or None."""
    if len(ssn) != 9:
        return "it should be 9 digits"
    if ssn[:3] in ("000", "666") or ssn[0] == "9" or ssn[3:5] == "00" or ssn[5:] == "0000":
        return "no Social Security number looks like that"
    if last4 and ssn[5:] != last4:
        return "the last four digits aren't the ones in SlowBooks"
    if ssn in seen:
        return "that number was already given for someone else"
    return None
