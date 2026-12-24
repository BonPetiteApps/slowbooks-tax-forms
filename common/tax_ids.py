"""Tax ID numbers: which kind one is, and whether it can be real."""
import re

BAD_EIN = {"00", "07", "08", "09", "17", "18", "19", "28", "29", "49", "69", "70", "78", "79", "89"}


def digits(text) -> str:
    return re.sub(r"\D", "", str(text or ""))


def kind(text: str) -> str:
    """EIN, SSN or ITIN by how it's written (12-3456789 or 123-45-6789), or "" when it
    has no dashes to tell by."""
    text = str(text or "").strip()
    if re.fullmatch(r"\d{2}-\d{7}", text):
        return "EIN"
    if re.fullmatch(r"\d{3}-\d{2}-\d{4}", text):
        return "ITIN" if text[0] == "9" else "SSN"
    return ""


def written(number: str, tin_type: str) -> str:
    n = digits(number)
    return f"{n[:2]}-{n[2:]}" if tin_type == "EIN" else f"{n[:3]}-{n[3:5]}-{n[5:]}"


def masked(number: str, tin_type: str) -> str:
    """As the IRS allows on a recipient's copy: the last four only."""
    n = digits(number)
    return f"XX-XXX{n[5:]}" if tin_type == "EIN" else f"XXX-XX-{n[5:]}"


def why_bad(number: str, tin_type: str) -> str | None:
    n = digits(number)
    if len(n) != 9:
        return "it should be 9 digits"
    if tin_type == "EIN":
        return "no EIN starts with those two digits" if n[:2] in BAD_EIN else None
    if tin_type == "ITIN":
        return None if n[0] == "9" else "an ITIN starts with 9"
    if n[:3] in ("000", "666") or n[0] == "9" or n[3:5] == "00" or n[5:] == "0000":
        return "no Social Security number looks like that"
    return None
