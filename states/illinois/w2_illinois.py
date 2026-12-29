"""Illinois' two records in the W-2 file: RS for each employee, as SSA lays it out, and RV,
three totals. From the EFW2 and EFW2C Specification Guide, IDR-986 (R-10/26).

RV is optional there; it lets Illinois check the sums. The guide also recommends a header
line before the file. It isn't made here: SSA doesn't take one, and the file goes to both.
"""
from decimal import Decimal

import efw2

STATE, NAME, CODE = "IL", "Illinois", "17"
UPLOAD = "Illinois' W-2 transmission program"
REPORT = "totals"
TESTED = ""  # nothing sent yet
NEEDS = ("account",)
EACH_YEAR = ()
D0 = Decimal("0")


def clean(s: dict) -> None:
    pass


def problems(s: dict) -> list[str]:
    if len(efw2.digits(s["account"])) not in (9, 12):
        return ["states IL account: your Illinois withholding account number, as on your IL-941: your EIN, "
                "9 digits, or 12 with the sequence number after it"]
    return []


def employee(c: dict, e: dict, ssn: str):
    mine = efw2.in_state(e, STATE)
    if not mine:
        return None
    return efw2.state_employee(CODE, e, ssn, efw2.digits(c["states"][STATE]["account"]), mine["wages"], mine["tax"])


def figures(c: dict, people: list[dict]) -> dict:
    mine = [s for e in people if (s := efw2.in_state(e, STATE))]
    return {"count": len(mine), "wages": sum((s["wages"] for s in mine), D0),
            "withheld": sum((s["tax"] for s in mine), D0)}


def notes(c: dict, people: list[dict]) -> list[str]:
    account, ein = efw2.digits(c["states"][STATE]["account"]), efw2.digits(c["ein"])
    out = ["Illinois' guide doesn't say how to write the account number in the file. If a test is refused, try it "
           "with and without the 3-digit sequence number, or ask REV.ElectronicFiling@illinois.gov"]
    if ein and account[:9] != ein:
        out.append("states IL account doesn't start with the company's EIN, and Illinois' numbers usually do")
    return out


def total(c: dict, people: list[dict], year: int):
    f = figures(c, people)
    return efw2.Record("RV").number(3, 9, f["count"]).money(10, 15, f["wages"]).money(25, 15, f["withheld"])
