"""Idaho's two records in the W-2 file: RS for each employee and RV, which is the
electronic Form 967. From the W-2 E-Filing Guide EPB00668 (10/02/2025), written for
2025 W-2s: check for a newer one.

Idaho wants its amounts in whole dollars, followed by 00 for the cents.
"""
from decimal import ROUND_HALF_UP, Decimal

import efw2

CODE = "16"
CYCLES = {"M": "monthly", "B": "semimonthly", "Q": "quarterly", "Y": "yearly"}
NEEDS = ("account", "filing_cycle", "payments")
D0 = Decimal("0")


def whole(v: Decimal) -> Decimal:
    return Decimal(v).quantize(Decimal("1"), rounding=ROUND_HALF_UP)


def problems(s: dict) -> list[str]:
    """s: the ID group under states in the inputs file, blanks as ""."""
    out = []
    if len(efw2.digits(s["account"])) != 9:
        out.append("states ID account: Idaho's withholding account number is 9 digits")
    if s["filing_cycle"] not in CYCLES:
        out.append("states ID filing_cycle: M (monthly), B (semimonthly), Q (quarterly) or Y (yearly)")
    if s["payments"] == "":
        out.append("states ID payments: what you paid Idaho for the year's withholding (Form 910), \"0\" if nothing")
    return out


def lines(e: dict) -> list[dict]:
    return [s for s in e["states"] if s["state"] == "ID"]


def employee(c: dict, e: dict, ssn: str):
    mine = lines(e)
    if not mine:
        return None
    r = efw2.person(efw2.Record("RS").text(3, 4, CODE), 10, e, ssn)
    r.number(150, 154, 0).number(203, 213, 0).number(214, 224, 0)
    r.number(248, 267, int(efw2.digits(c["states"]["ID"]["account"]))).text(274, 275, CODE)
    r.money(276, 11, whole(mine[0]["wages"])).money(287, 11, whole(mine[0]["tax"]))
    return r.number(309, 319, 0).number(320, 330, 0)


def figures(c: dict, people: list[dict]) -> dict:
    """Form 967's amounts. Negative due: a refund."""
    mine = [s for e in people for s in lines(e)]
    f = {"count": len(mine), "wages": whole(sum((s["wages"] for s in mine), D0)),
         "withheld": whole(sum((s["tax"] for s in mine), D0)), "payments": whole(Decimal(c["states"]["ID"]["payments"]))}
    f["due"] = f["withheld"] - f["payments"]
    return f


def notes(c: dict, people: list[dict]) -> list[str]:
    f, out = figures(c, people), []
    for k, name in (("wages", "wages"), ("tax", "tax")):
        each = sum((whole(s[k]) for e in people for s in lines(e)), D0)
        total = f["wages" if k == "wages" else "withheld"]
        if each != total:
            out.append(f"Idaho {name}: the W-2s rounded one by one add to {each}, the total rounded is {total}. "
                       "That's rounding, and the guide asks for both; if TAP objects, this is why")
    if f["due"]:
        out.append(f"Idaho Form 967: withheld {f['withheld']}, paid {f['payments']}: "
                   + (f"{f['due']} due" if f["due"] > 0 else f"{-f['due']} to be refunded"))
    return out


def total(c: dict, people: list[dict], year: int):
    f = figures(c, people)
    due, sign = abs(f["due"]), "-" if f["due"] < 0 else ""
    r = efw2.Record("RV").text(3, 11, efw2.digits(c["ein"]))
    r.text(12, 15, efw2.plain(c["name"], "").replace(" ", "")[:4])
    r.number(16, 24, int(efw2.digits(c["states"]["ID"]["account"]))).text(25, 25, c["states"]["ID"]["filing_cycle"])
    r.text(26, 31, f"12{year}").money(32, 11, f["wages"]).money(43, 11, f["withheld"]).money(54, 11, f["payments"])
    r.number(65, 86, 0).money(87, 11, due).text(98, 98, sign)
    r.number(99, 109, 0).number(110, 120, 0)  # penalty and interest: left for Idaho to bill
    r.money(121, 11, due).text(132, 132, sign).number(133, 139, f["count"]).number(140, 146, 0).text(147, 147, "0")
    return r.number(148, 154, f["count"]).number(155, 165, 0).money(166, 11, due).text(177, 177, sign)
