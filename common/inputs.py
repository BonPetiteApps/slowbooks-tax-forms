"""Reading what you typed in a form's inputs.json."""
from decimal import Decimal, InvalidOperation


class InputError(ValueError):
    """Something in the inputs file that can't be read as meant."""


def money(v, what: str) -> Decimal:
    try:
        d = Decimal(str(v).replace(",", "").replace("$", "").strip())
    except InvalidOperation:
        d = Decimal("NaN")
    if not d.is_finite():
        raise InputError(f"{what} in the inputs file isn't an amount: {v!r}")
    return d


def blank(v) -> bool:
    return v is None or (isinstance(v, str) and not v.strip())


def tidy(inp: dict, groups, choices: dict) -> dict:
    """The inputs without their blanks: null or "" means the same as leaving it out."""
    inp = {k: v for k, v in inp.items() if not blank(v)}
    for k in groups:
        if k in inp:
            if not isinstance(inp[k], dict):
                raise InputError(f"'{k}' in the inputs file must be a group: \"{k}\": {{ ... }}")
            inp[k] = {a: b for a, b in inp[k].items() if not blank(b)}
    for k, allowed in choices.items():
        if k in inp and inp[k] not in allowed:
            raise InputError(f"{k} in the inputs file is {inp[k]!r}: use one of {', '.join(allowed)}")
    return inp


def dollars_cents(v: Decimal) -> tuple[str, str]:
    v = v.quantize(Decimal("0.01"))
    sign = "-" if v < 0 else ""
    whole, cents = divmod(abs(v) * 100, 100)
    return f"{sign}{int(whole):,}", f"{int(cents):02d}"
