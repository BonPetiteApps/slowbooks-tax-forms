"""Who gets a 1099 and what's on it: SlowBooks' totals, with inputs.json on top, and
what's wrong with them.

figures() returns (payer, forms, problems, notes, left_out). A form is one 1099-NEC or
1099-MISC for one vendor. A problem stops the upload file from being written; a note is
something to look at.
"""
import re
import unicodedata
from decimal import Decimal, InvalidOperation

import tax_ids
from filing import older

YEARS = {2026}  # the years whose rules and form these are
D0, CENT = Decimal("0"), Decimal("0.01")
ANY = CENT
EXPENSES = " (Enter Expenses)"
# Each box's amount: what it's for, and the least that needs a form (IRS instructions, Rev. December 2026).
# None: goes along on a form that is needed for another box, but doesn't need one by itself.
BOXES = {
    "NEC": {"1a": ("nonemployee compensation", Decimal(2000)), "1d": ("overtime in box 1a", None),
            "3": ("excess golden parachute payments", ANY), "4": ("federal income tax withheld", ANY)},
    "MISC": {"1": ("rents", Decimal(2000)), "2": ("royalties", Decimal(10)), "3": ("other income", Decimal(2000)),
             "4": ("federal income tax withheld", ANY), "5": ("fishing boat proceeds", ANY),
             "6": ("medical and health care", Decimal(2000)),
             "8": ("substitute payments for dividends or interest", Decimal(10)),
             "9": ("crop insurance", Decimal(2000)), "10": ("gross proceeds paid to an attorney", Decimal(600)),
             "11": ("fish purchased for resale", Decimal(600)), "12": ("section 409A deferrals", Decimal(2000)),
             "14": ("overtime in box 3", None), "15": ("nonqualified deferred compensation", ANY)}}
TOTAL_1096 = {"NEC": ("1a", "3"), "MISC": ("1", "2", "3", "5", "6", "8", "9", "10", "11")}
LATER = ("8", "10")  # MISC boxes that give you until mid-February to send the recipient's copy

PERSON = ("first", "middle", "last", "suffix")
PLACE = ("address", "address2", "city", "state", "zip")
VENDOR = (*PERSON, "name", "name2", *PLACE, "tax_id", "tin_type")
OTHER = ("who", "skip", "box", "amounts", "state_tax")
COMPANY = ("name", "address", "address2", "city", "state", "zip", "ein")
CONTACT = ("name", "phone", "email")
STARTER = {
    "company": dict.fromkeys(COMPANY, ""),
    "contact": dict.fromkeys(CONTACT, ""),
    "combined_states": [],
    "state_accounts": {},
    "vendors": {},
}
NOT_A_PERSON = re.compile(r"(?i)\b(llc|l\.l\.c|inc|corp|co|company|ltd|lp|llp|pllc|pc|trust|estate|services?|bank|"
                          r"group|partners|associates|and|sons|shop|store|construction|plumbing|electric)\b|[&\d]")
CORPORATION = re.compile(r"(?i)\b(inc|incorporated|corp|corporation)\b")
US = set("AL AK AZ AR CA CO CT DE DC FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND "
         "OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY AS GU MP PR VI AA AE AP".split())


class InputError(ValueError):
    pass


def clean(text, keep: str) -> str:
    """Letters, digits, single spaces and the marks in keep: what IRIS takes."""
    s = str(text or "").replace("\u2019", "'").replace(".", "")
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return " ".join(re.sub(rf"[^A-Za-z0-9 {re.escape(keep)}]", " ", s).split())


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


def box_name(given: str, what: str) -> tuple[str, str]:
    """"MISC 10" -> ("MISC", "10")."""
    m = re.fullmatch(r"(?i)\s*(?:1099-)?(NEC|MISC)\s+(?:box\s+)?(\w+)\s*", str(given))
    if not m or m[2].lower() not in BOXES[m[1].upper()]:
        raise InputError(f"{what}: {given!r} should be a form and box, like \"NEC 1a\" or \"MISC 1\"")
    return m[1].upper(), m[2].lower()


def payer_of(inp: dict) -> dict:
    co, contact = group(inp, "company"), group(inp, "contact")
    p = {k: str(co.get(k) or "").strip() for k in COMPANY}
    p.update({"contact": str(contact.get("name") or "").strip(), "phone": str(contact.get("phone") or "").strip(),
              "email": str(contact.get("email") or "").strip()})
    p["combined"] = [str(s).strip().upper() for s in inp.get("combined_states") or []]
    p["accounts"] = {k.upper(): str(v or "").strip() for k, v in group(inp, "state_accounts").items()}
    return p


def split_name(name: str) -> dict | None:
    """First, middle and last of a person's name, or None when it isn't plainly one."""
    if NOT_A_PERSON.search(name):
        return None
    if "," in name:
        last, _, rest = name.partition(",")
        words = [*rest.split(), last.strip()]
    else:
        words = name.split()
    if not 2 <= len(words) <= 3 or not all(words):
        return None
    return {"first": words[0], "middle": words[1] if len(words) == 3 else "", "last": words[-1]}


def vendor_of(sb: dict, mine: dict, key: str) -> dict:
    """One vendor: SlowBooks' record, then what inputs.json says instead."""
    who = sb.get("name") or mine.get("who") or f"vendor {key}"
    if sb and mine.get("who") and mine["who"] != who:
        raise InputError(f"vendor {key} is {who} in SlowBooks but {mine['who']} in the inputs file: "
                         "check that the entries are under the right vendor")
    v = {"id": key, "who": who, "country": str(sb.get("country") or "US").strip(), "w9": sb.get("w9"),
         "address": sb.get("address1"), "address2": sb.get("address2"), "city": sb.get("city"),
         "state": sb.get("state"), "zip": sb.get("zip"), "tax_id": sb.get("tax_id"), "tin_type": "",
         "name": "", "name2": "", **dict.fromkeys(PERSON, "")}
    v.update({k: x for k, x in mine.items() if k in VENDOR and x})
    v = {k: x if k == "w9" else str(x or "").strip() for k, x in v.items()}
    v["state"] = v["state"].upper()
    v["no_tin"] = v["tax_id"].lower() == "none"
    if v["no_tin"]:
        v["tax_id"] = ""
    v["tin_type"] = v["tin_type"].upper() or tax_ids.kind(v["tax_id"])
    v["person"] = bool(v["first"] or v["last"])
    if not v["person"] and not v["name"]:
        person = split_name(who) if v["tin_type"] in ("SSN", "ITIN") else None
        if person:
            v.update(person, person=True)
        elif v["tin_type"] not in ("SSN", "ITIN"):
            v["name"] = str(sb.get("company") or "").strip() or who
    return v


def shown_name(v: dict) -> str:
    return " ".join(filter(None, (v[k] for k in PERSON))) if v["person"] else v["name"] or v["who"]


def amounts_of(sb: dict, mine: dict, who: str) -> dict:
    """{"NEC": {"1a": 5000}} for a vendor, or {} when a MISC vendor's box isn't said yet."""
    if mine.get("amounts"):
        out: dict[str, dict] = {}
        for form, boxes in group(mine, "amounts").items():
            for box, x in group(mine["amounts"], form).items():
                f, b = box_name(f"{form} {box}", f"amounts for {who}")
                if x not in (None, ""):
                    out.setdefault(f, {})[b] = money(x, f"{f} box {b} for {who}")
        return out
    total = Decimal(str(sb.get("counts") or 0)).quantize(CENT)
    if mine.get("box"):
        form, box = box_name(mine["box"], f"box for {who}")
    elif (sb.get("type") or "NEC").upper() == "NEC":
        form, box = "NEC", "1a"
    else:
        return {}
    return {form: {box: total}} if total > 0 else {form: {}}


def needed(form: str, boxes: dict) -> bool:
    return any(least is not None and boxes.get(b, D0) >= least for b, (_, least) in BOXES[form].items())


def check_place(p: dict, who: str, where: str) -> list[str]:
    out = []
    if missing := [k for k in ("address", "city", "state", "zip") if not p[k]]:
        out.append(f"{who}: no {', '.join(missing)}{where}")
    if p["state"] and p["state"].upper() not in US:
        out.append(f"{who}: state {p['state']!r} should be its two letters{where}")
    if p["zip"] and len(tax_ids.digits(p["zip"])) not in (5, 9):
        out.append(f"{who}: ZIP {p['zip']!r} should be 5 or 9 digits{where}")
    for k in ("address", "address2"):
        if len(clean(p[k], "-/")) > 35:
            out.append(f"{who}: {k} is longer than the 35 characters IRIS takes: shorten it{where}")
    return out


def check_payer(p: dict) -> list[str]:
    out = [] if p["name"] else ["company name: missing"]
    out += check_place(p, "company", "")
    if why := tax_ids.why_bad(p["ein"], "EIN"):
        out.append(f"company ein: {why}")
    if len(clean(p["name"], "-#()&'")) > 80:
        out.append("company name: longer than the 80 characters IRIS takes")
    if len(tax_ids.digits(p["phone"])) != 10:
        out.append("contact phone: 10 digits. It's printed on each 1099")
    return out


def check_vendor(v: dict) -> list[str]:
    who, where, out = v["who"], " (in SlowBooks, or under vendors in inputs.json)", []
    if v["country"].upper() not in ("US", "USA", "UNITED STATES", ""):
        out.append(f"{who}: is in {v['country']}. A foreign vendor usually isn't a 1099: ask your preparer, and "
                   "\"skip\": true leaves them out")
    if not v["no_tin"]:
        if not v["tax_id"]:
            out.append(f"{who}: no tax ID{where}. If they never gave one, put \"tax_id\": \"none\"")
        elif v["tin_type"] not in ("EIN", "SSN", "ITIN"):
            out.append(f"{who}: is the tax ID an EIN or an SSN? Write it with its dashes in SlowBooks, or add "
                       "\"tin_type\": \"EIN\" or \"SSN\"")
        elif why := tax_ids.why_bad(v["tax_id"], v["tin_type"]):
            out.append(f"{who}: {v['tin_type']}: {why}")
    if v["person"] and not (v["first"] and v["last"]):
        out.append(f"{who}: give both first and last")
    elif not v["person"] and not v["name"] and v["tax_id"] and v["tin_type"] in ("SSN", "ITIN"):
        out.append(f"{who}: with an SSN, the name should be the person's, as on their W-9: give first and last")
    if v["person"] and any(len(clean(v[k], "-")) > 20 for k in PERSON):
        out.append(f"{who}: first, middle and last names have room for 20 characters each")
    if len(clean(v["name"], "-#()&'")) > (40 if v["name2"] else 80):
        out.append(f"{who}: the name is longer than IRIS takes (two lines of 40)")
    if len(clean(v["name2"], "-#()&'/%")) > 40:
        out.append(f"{who}: name2 is longer than 40 characters")
    return out + check_place(v, who, where)


def figures(data: dict, inp: dict) -> tuple[dict, list[dict], list[str], list[str], list[str]]:
    """data: slowbooks.json. inp: inputs.json."""
    year, problems = int(data["year"]), []
    notes = [f"'{k}' in the inputs file isn't a setting this script knows: ignored"
             for k in inp if k not in (*STARTER, "bso_user_id")]
    payer, entries = payer_of(inp), group(inp, "vendors")
    problems += check_payer(payer)
    if year not in YEARS:
        problems.append(f"the amounts and form here are for {', '.join(map(str, sorted(YEARS)))}, not {year}: "
                        "the IRS changes them")
    if older(data, "2.33.4"):
        notes.append(f"SlowBooks {data['slowbooks_version']} counts bills paid by credit card toward a 1099, and they "
                     "don't belong there. Update to 2.33.5 and read again, or give \"amounts\" for vendors paid by card")
    if older(data, "2.33.5"):
        notes.append(f"SlowBooks {data['slowbooks_version']} doesn't count what you paid a vendor ahead of their bills. "
                     "2.33.5 does: update and read again if you did that")
    marked = {str(v["id"]): v for v in data["vendors"] if v["is_1099"]}
    unmarked = {str(v["id"]): v for v in data["vendors"] if not v["is_1099"]}
    forms, left_out, by_tin = [], [], {}

    for key in [*marked, *(k for k in entries if k not in marked)]:
        sb, mine = marked.get(key) or unmarked.get(key) or {}, group(entries, key)
        who = sb.get("name") or mine.get("who") or f"vendor {key}"
        notes += [f"{who}: '{k}' isn't a setting this script knows: ignored" for k in mine if k not in (*VENDOR, *OTHER)]
        if mine.get("skip") is True:
            left_out.append(f"{who}: skip, in inputs.json")
            continue
        if key not in marked and not mine.get("amounts") and not (sb and mine.get("box")):
            if sb.get("name") or any(x for k, x in mine.items() if k != "who"):
                notes.append(f"{who}: isn't marked as a 1099 vendor in SlowBooks, so give \"amounts\" to add a 1099")
            continue
        kind = (sb.get("type") or "NEC").upper()
        if kind not in BOXES and not (mine.get("box") or mine.get("amounts")):
            notes.append(f"{who}: is a 1099-{kind} vendor, and this script makes only NEC and MISC: file it another way")
            continue
        counts, paid = (Decimal(str(sb.get(k) or 0)).quantize(CENT) for k in ("counts", "paid"))
        v, amounts = vendor_of(sb, mine, key), amounts_of(sb, mine, who)
        if sb and not mine.get("amounts") and paid - counts >= CENT:
            how = {k: Decimal(str(x)) for k, x in (sb.get("paid_from") or {}).items()}
            direct = older(data, "2.33.6") and any(k.endswith(EXPENSES) for k in how)
            notes.append(f"{who}: paid {paid:,.2f} in all, and SlowBooks counts {counts:,.2f} toward a 1099."
                         + (" From " + ", ".join(f"{k} {x:,.2f}" for k, x in how.items()) + "." if how else "")
                         + (" SlowBooks counts Enter Expenses only from 2.33.6 on. If that came from a bank account, "
                            "update and read again, or give \"amounts\" with it added" if direct else
                            " Leaving out a card is right; leaving out a bank account may not be"))
        if not amounts:
            if counts >= 10:
                problems.append(f"{who}: paid {counts:,.2f} as a MISC vendor. Which box? Add e.g. \"box\": \"MISC 1\" "
                                "(rents) under vendors")
            continue
        if sb and mine.get("amounts"):
            put = sum((x for f, b in amounts.items() for k, x in b.items() if BOXES[f][k][1] is not None and k != "4"), D0)
            if put != counts:
                notes.append(f"{who}: the amounts in inputs.json add to {put:,.2f}; SlowBooks counts {counts:,.2f}")
        state = {k: str(x or "").strip() for k, x in group(mine, "state_tax").items()}
        made = []
        for form, boxes in amounts.items():
            boxes = {b: x for b, x in boxes.items() if x}
            if needed(form, boxes):
                made.append({"form": form, "vendor": v, "box": boxes, "state": {}})
            elif boxes:
                left_out.append(f"{who}: {form} " + ", ".join(f"box {b} {x:,.2f}" for b, x in boxes.items())
                                + ", under the amount that needs a form")
        if made and state:
            st = state.get("state", "").upper()
            tax = money(state.get("withheld") or 0, f"state_tax withheld for {who}")
            income = money(state.get("income") or 0, f"state_tax income for {who}")
            if st not in US or not (tax or income):
                raise InputError(f"state_tax for {who}: give state, and withheld or income")
            made[0]["state"] = {"state": st, "withheld": tax, "income": income,
                                "account": payer["accounts"].get(st, "")}
            if not made[0]["state"]["account"]:
                problems.append(f"{who}: has {st} tax or income, so state_accounts needs your {st} number")
        if made:
            problems += check_vendor(v)
            if v["no_tin"]:
                notes.append(f"{who}: no tax ID. The IRS may bill a penalty, and 24% should have been held back from "
                             "what you paid them")
            elif sb and not v["w9"]:
                notes.append(f"{who}: no W-9 on file in SlowBooks")
            if CORPORATION.search(shown_name(v)) and not ({"6", "10"} & {b for f in made for b in f["box"]}):
                notes.append(f"{who}: looks like a corporation, which usually doesn't get a 1099 except for legal or "
                             "medical payments. \"skip\": true leaves it out")
            if v["person"] and not mine.get("first") and sb:
                notes.append(f"{who}: the IRS file will say first {v['first']!r}, last {v['last']!r}: is that what their "
                             "W-9 says?")
        if v["tax_id"]:
            by_tin.setdefault(tax_ids.digits(v["tax_id"]), []).append((who, amounts))
        forms += made

    for same in by_tin.values():
        both: dict[str, dict] = {}
        for _, amounts in same:
            for f, boxes in amounts.items():
                for b, x in boxes.items():
                    both.setdefault(f, {})[b] = both.get(f, {}).get(b, D0) + x
        if len(same) > 1 and any(needed(f, boxes) for f, boxes in both.items()):
            sums = {f: sum((a.get(f, {}).get(b, D0) for _, a in same), D0) for f, b in (("NEC", "1a"), ("MISC", "1"))}
            problems.append(f"{' and '.join(w for w, _ in same)} have the same tax ID. The IRS wants one form with the "
                            f"total (NEC {sums['NEC']:,.2f}, rents {sums['MISC']:,.2f}): put it under \"amounts\" for "
                            "one and \"skip\": true for the other")
    least = BOXES["NEC"]["1a"][1]
    big = [v for k, v in unmarked.items() if k not in entries and Decimal(str(v["paid"])) >= least]
    notes += [f"{v['name']}: paid {Decimal(str(v['paid'])):,.2f}, cards included, and isn't marked as a 1099 vendor: "
              "should it be?" for v in big]
    for st in payer["combined"]:
        if st not in US:
            problems.append(f"combined_states: {st!r} should be a state's two letters")
    forms.sort(key=lambda f: (f["form"] != "NEC", f["vendor"]["who"].lower()))
    return payer, forms, problems, notes, left_out


def total(forms: list[dict], form: str, box: str) -> Decimal:
    return sum((f["box"].get(box, D0) for f in forms if f["form"] == form), D0)
