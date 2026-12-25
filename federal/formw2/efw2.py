"""The EFW2 wage file: SSA Publication 42-007, tax year 2026 (version of 12/7/2026).

Each record is 512 characters and starts with two letters:
  RA submitter   RE employer   RW employee   RO employee, less common boxes
  RT totals of RW   RU totals of RO   RF end of file
RS and RV are for a state; SSA doesn't read them. See states/.
"""
import re
import unicodedata
from decimal import Decimal

from tax_ids import BAD_EIN, digits  # noqa: F401

YEARS = {2026}  # tax years this layout was checked for
D0 = Decimal("0")

# box: (first position on the employee's record, first position on the totals record)
RW = {"1": (188, 10), "2": (199, 25), "3": (210, 40), "4": (221, 55), "5": (232, 70), "6": (243, 85),
      "7": (254, 100), "10": (276, 130), "12D": (287, 145), "12E": (298, 160), "12F": (309, 175),
      "12G": (320, 190), "12H": (331, 205), "11-457": (353, 235), "12W": (364, 250), "11": (375, 265),
      "12Q": (386, 280), "12C": (408, 310), "12V": (419, 340), "12Y": (430, 355), "12AA": (441, 370),
      "12BB": (452, 385), "12DD": (463, 295), "12FF": (474, 400)}
RO = {"8": (12, 10), "12R": (34, 40), "12S": (45, 55), "12T": (56, 70), "12M": (67, 85), "12N": (78, 100),
      "12Z": (89, 115), "12EE": (111, 145), "12GG": (122, 160), "12HH": (133, 175), "12II": (144, 190),
      "12A": (155, 205), "12B": (166, 220), "12J": (177, 235), "12K": (188, 250), "12L": (199, 265),
      "12P": (210, 280), "12TA": (221, 295), "12TP": (232, 310), "12TT": (243, 325)}
# Amounts the layout has that this doesn't fill (territories, sick pay withheld by others): zeros
ZERO = {"RO": (23, 275, 286, 297, 308, 319, 330, 341, 363, 374), "RT": (325,),
        "RU": (25, 355, 370, 385, 400, 415, 430, 445, 460, 475)}


def plain(text, keep: str = "-'") -> str:
    """Upper-case letters and digits as the file takes them: no accents, no punctuation
    but the kinds in keep."""
    s = str(text or "").replace("\u2019", "'").replace(",", " ")
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return " ".join(re.sub(rf"[^A-Za-z0-9 {re.escape(keep)}]", "", s).upper().split())


class Record:
    def __init__(self, kind: str):
        self.chars = list(kind.ljust(512))

    def text(self, first: int, last: int, value) -> "Record":
        value = str(value or "")
        width = last - first + 1
        if len(value) > width or not value.isascii() or not value.isprintable():
            raise ValueError(f"{''.join(self.chars[:2])} {first}-{last}: {value!r} doesn't fit")
        self.chars[first - 1:last] = value.ljust(width)
        return self

    def number(self, first: int, last: int, value: int) -> "Record":
        width = last - first + 1
        if value < 0 or len(str(value)) > width:
            raise ValueError(f"{''.join(self.chars[:2])} {first}-{last}: {value} doesn't fit")
        self.chars[first - 1:last] = str(value).zfill(width)
        return self

    def money(self, first: int, width: int, amount: Decimal) -> "Record":
        cents = Decimal(amount) * 100
        if cents != cents.to_integral_value():
            raise ValueError(f"{amount} has a part of a cent")
        return self.number(first, first + width - 1, int(cents))

    def __str__(self) -> str:
        return "".join(self.chars)


def address(rec: Record, first: int, who: dict) -> Record:
    """The address block, laid out the same on every record: suite, street, city,
    state, ZIP, ZIP+4."""
    zip_code = digits(who["zip"])
    return (rec.text(first, first + 21, plain(who["address2"], "-'#/"))
            .text(first + 22, first + 43, plain(who["address"], "-'#/"))
            .text(first + 44, first + 65, plain(who["city"]))
            .text(first + 66, first + 67, plain(who["state"]))
            .text(first + 68, first + 72, zip_code[:5]).text(first + 73, first + 76, zip_code[5:]))


def person(rec: Record, first: int, e: dict, ssn: str) -> Record:
    """SSN, name and address: the same block on RW (from 3) and RS (from 10)."""
    rec.text(first, first + 8, ssn or "000000000")
    for start, width, k in ((9, 15, "first"), (24, 15, "middle"), (39, 20, "last"), (59, 4, "suffix")):
        rec.text(first + start, first + start + width - 1, plain(e[k])[:width].rstrip())
    return address(rec, first + 63, e)


def in_state(e: dict, state: str) -> dict | None:
    """The employee's wages and tax for one state, or None."""
    return next((s for s in e["states"] if s["state"] == state), None)


def state_employee(code: str, e: dict, ssn: str, account: str, wages: Decimal, tax: Decimal) -> Record:
    """The RS record as SSA lays it out, for a state's module to change where its guide
    differs. Unemployment and local amounts are zeros."""
    r = person(Record("RS").text(3, 4, code), 10, e, ssn)
    r.number(203, 213, 0).number(214, 224, 0).text(248, 267, account).text(274, 275, code)
    return r.money(276, 11, wages).money(287, 11, tax).number(309, 319, 0).number(320, 330, 0)


def submitter(c: dict) -> Record:
    name = plain(c["name"], "-'&")
    r = Record("RA").text(3, 11, digits(c["ein"])).text(12, 19, c["bso_user_id"].upper())
    r.text(29, 29, "1" if c["resubmission_wfid"] else "0").text(30, 35, c["resubmission_wfid"].upper())
    r.text(36, 37, "98").text(38, 94, name)
    address(r, 95, c)
    r.text(217, 273, name)
    address(r, 274, c)
    r.text(396, 422, plain(c["contact"])).text(423, 437, digits(c["phone"])).text(438, 442, digits(c["extension"]))
    return r.text(446, 485, c["email"]).text(500, 500, "L")


def employer(c: dict, year: int) -> Record:
    r = Record("RE").number(3, 6, year).text(8, 16, digits(c["ein"])).text(26, 26, "1" if c["closing"] else "0")
    r.text(40, 96, plain(c["name"], "-'&"))
    address(r, 97, c)
    r.text(174, 174, c["kind"]).text(219, 219, c["employment"]).text(221, 221, "0")
    r.text(222, 248, plain(c["contact"])).text(249, 263, digits(c["phone"])).text(264, 268, digits(c["extension"]))
    return r.text(279, 318, c["email"]).text(319, 328, c["employer_pin"])


def employee(e: dict, ssn: str) -> Record:
    r = person(Record("RW"), 3, e, ssn)
    for box, (at, _) in RW.items():
        r.money(at, 11, e["box"].get(box, D0))
    for at, flag in ((486, "statutory"), (488, "retirement"), (489, "sick_pay")):
        r.text(at, at, "1" if e[flag] else "0")
    for at, code in zip((490, 493), e["14b"]):
        r.text(at, at + 2, code)
    return r


def optional(e: dict) -> Record | None:
    """The employee's RO record, only when one of its boxes has an amount."""
    if not any(e["box"].get(b) for b in RO):
        return None
    r = Record("RO")
    for box, (at, _) in RO.items():
        r.money(at, 11, e["box"].get(box, D0))
    for at in ZERO["RO"]:
        r.money(at, 11, D0)
    return r


def totals(kind: str, boxes: dict, people: list[dict]) -> Record:
    r = Record(kind).number(3, 9, len(people))
    for box, (_, at) in boxes.items():
        r.money(at, 15, sum((e["box"].get(box, D0) for e in people), D0))
    for at in ZERO[kind]:
        r.money(at, 15, D0)
    return r


def build(year: int, c: dict, people: list[dict], ssns: dict, state=None) -> list[str]:
    """Every record, in the order SSA asks for. state: a module from states/, whose
    records go in too, or None."""
    out, with_ro = [submitter(c), employer(c, year)], []
    for e in people:
        out.append(employee(e, ssns[e["id"]]))
        if ro := optional(e):
            out.append(ro)
            with_ro.append(e)
        if state and (rs := state.employee(c, e, ssns[e["id"]])):
            out.append(rs)
    out.append(totals("RT", RW, people))
    if with_ro:
        out.append(totals("RU", RO, with_ro))
    if state and any(str(r).startswith("RS") for r in out) and (rv := state.total(c, people, year)):
        out.append(rv)
    out.append(Record("RF").number(8, 16, len(people)))
    return [str(r) for r in out]


def text(records: list[str]) -> bytes:
    return "".join(r + "\r\n" for r in records).encode("ascii")


def read_back(data: bytes) -> dict:
    """The finished file, read by position as SSA would: what each box adds up to, and
    whether its own totals agree. Stops if the file isn't well formed."""
    lines = data.decode("ascii").split("\r\n")
    if lines.pop() != "" or any(len(x) != 512 for x in lines):
        raise ValueError("a record isn't 512 characters")
    order = "".join(x[1] for x in lines)
    if not re.fullmatch(r"AE(WO?S*)+TU?V?F", order):
        raise ValueError(f"the records are out of order: {order}")

    def cents(line, at, width):
        return Decimal(int(line[at - 1:at - 1 + width])) / 100
    out = {}
    for each, total, boxes in (("RW", "RT", RW), ("RO", "RU", RO)):
        rows = [x for x in lines if x[:2] == each]
        sums = next((x for x in lines if x[:2] == total), None)
        if bool(rows) != bool(sums) or (sums and int(sums[2:9]) != len(rows)):
            raise ValueError(f"the {total} record doesn't count the {each} records")
        for box, (at, tot) in boxes.items():
            out[box] = sum((cents(x, at, 11) for x in rows), D0)
            if sums and cents(sums, tot, 15) != out[box]:
                raise ValueError(f"box {box}: the total isn't the sum of the W-2s")
    if int(lines[-1][7:16]) != sum(x[:2] == "RW" for x in lines):
        raise ValueError("the last record doesn't count the W-2s")
    return out
