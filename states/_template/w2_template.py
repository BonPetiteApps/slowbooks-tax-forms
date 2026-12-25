"""UNTESTED TEMPLATE for a state's records in the W-2 file. It isn't for any real state.

It makes the RS record exactly as SSA's Publication 42-007 lays it out, and a made-up RV
record. Your state's guide decides what's right: see states/README.md for the steps.
Then replace this with the name, number and date of the guide you followed.
"""
from decimal import Decimal

import efw2

# YOUR STATE: these eight
STATE, NAME, CODE = "XX", "Template", "00"  # CODE: the state's number in SSA's Appendix F
UPLOAD = "the state's website"
REPORT = "totals"
TESTED = ""  # leave empty until the state has accepted a file: "2027-01-20, accepted by ..."
NEEDS = ("account",)  # what to ask for in inputs.json
EACH_YEAR = ()  # those of NEEDS that change every year, such as what you paid
D0 = Decimal("0")


def clean(s: dict) -> None:
    """YOUR STATE: tidy the settings as typed. s: the state's group in inputs.json,
    blanks as "". For an amount, use figures_w2.money, as Idaho does."""


def problems(s: dict) -> list[str]:
    """YOUR STATE: what's missing or wrong, in words that say what to do."""
    out = []
    if not s["account"]:  # better: check how many digits it should have
        out.append(f"states {STATE} account: your withholding account number")
    return out


def amount(v: Decimal) -> Decimal:
    """YOUR STATE: dollars and cents here. For whole dollars, see whole() in Idaho's."""
    return v


def employee(c: dict, e: dict, ssn: str):
    """The RS record."""
    mine = efw2.in_state(e, STATE)
    if not mine:
        return None
    account = efw2.digits(c["states"][STATE]["account"])  # drops letters: some states' numbers have them
    r = efw2.state_employee(CODE, e, ssn, account, amount(mine["wages"]), amount(mine["tax"]))
    # YOUR STATE: change what the guide has different, for example
    #   r.number(150, 154, 0)      zeros where SSA has blanks
    #   r.text(5, 9, "00000")      a taxing entity code
    return r


def figures(c: dict, people: list[dict]) -> dict:
    """The state's totals. The worksheet shows each one by the name given here."""
    mine = [s for e in people if (s := efw2.in_state(e, STATE))]
    return {"count": len(mine), "wages": sum((amount(s["wages"]) for s in mine), D0),
            "withheld": sum((amount(s["tax"]) for s in mine), D0)}


def notes(c: dict, people: list[dict]) -> list[str]:
    """YOUR STATE: things to look at that shouldn't stop the file, such as tax still due."""
    return []


def total(c: dict, people: list[dict], year: int):
    """The RV record. YOUR STATE: every position here is made up, as SSA leaves the whole
    record to the state. If yours has none, just return None."""
    f = figures(c, people)
    r = efw2.Record("RV").text(3, 4, CODE).number(5, 11, f["count"])
    return r.money(12, 15, f["wages"]).money(27, 15, f["withheld"])
