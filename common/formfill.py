"""Shared helpers for filling IRS fillable PDFs (pypdf).

fill(form_path, values) returns a PdfWriter with the values set; save() writes it.
values: full field name -> text, or a check box's on-value such as "/1".
"""
import pathlib
import re
import sys
from decimal import Decimal, ROUND_HALF_UP

from pypdf import PdfReader, PdfWriter
from pypdf.generic import BooleanObject, DictionaryObject, NameObject, TextStringObject

COURIER = "/Cour"


def need_form(form_path: str) -> None:
    """Stop with a plain sentence when the blank form isn't there."""
    if not pathlib.Path(form_path).is_file():
        name = pathlib.Path(form_path).name
        sys.exit(f"no blank form at {form_path}: download it from "
                 f"https://www.irs.gov/pub/irs-pdf/{name} or point to it with --form")


def full_name(box) -> str:
    names = []
    while box:
        if "/T" in box:
            names.insert(0, box["/T"])
        box = box["/Parent"].get_object() if "/Parent" in box else None
    return ".".join(names)


def fitted(text: str, rect, largest: int = 10) -> float:
    """The largest Courier up to 10 points (or largest), but no smaller than 5, that fits the box.
    A Courier letter is 0.6 of its size wide; pypdf puts 1.4 between lines."""
    lines = text.split("\n")
    wide, high = float(rect[2] - rect[0]) - 4, float(rect[3] - rect[1])
    size = min(largest, wide / (0.6 * max(map(len, lines)) or 1), high / (1.4 * len(lines)) if len(lines) > 1 else largest)
    return max(5, int(size * 2) / 2)


def use_courier(writer: PdfWriter, shrink: dict | None = None, size: int = 10) -> None:
    """IRS instructions ask for Courier "if possible", 10-point (12 on the 940). Point
    every text box at it, one of the fonts every PDF viewer has built in.
    With shrink (the values), a box its text wouldn't fit gets a smaller size."""
    acro = writer._root_object["/AcroForm"]
    font = DictionaryObject({
        NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"),
        NameObject("/BaseFont"): NameObject("/Courier"),
        NameObject("/Encoding"): NameObject("/WinAnsiEncoding")})
    acro["/DR"]["/Font"][NameObject(COURIER)] = writer._add_object(font)
    for page in writer.pages:
        for a in page.get("/Annots") or []:
            a = a.get_object()
            if "/DA" in a:
                text = shrink.get(full_name(a)) if shrink else None
                fits = fitted(text, a["/Rect"], size) if text else size
                a[NameObject("/DA")] = TextStringObject(f"{COURIER} {fits:g} Tf 0 g")


def fill(form_path: str, vals: dict, font: str = "courier", flatten: bool = False,
         shrink: bool = False, size: int = 10) -> PdfWriter:
    reader = PdfReader(form_path)
    writer = PdfWriter(clone_from=reader)
    acro = writer._root_object["/AcroForm"]
    if "/XFA" in acro:  # the XFA copy would make Acrobat ignore what we fill
        del acro["/XFA"]
    # Every filled box gets its own drawn appearance, so viewers are told to
    # use it rather than redraw the box their own way. (Mac Preview redraws
    # anyway; see the README.)
    acro[NameObject("/NeedAppearances")] = BooleanObject(False)
    if font == "courier":
        use_courier(writer, vals if shrink else None, size)
    known = set(reader.get_fields())
    missing = [f for f in vals if f not in known]
    if missing:
        sys.exit(f"these fields aren't on this form (a new revision?): {missing[:5]}")
    for page in writer.pages:
        writer.update_page_form_field_values(page, vals, auto_regenerate=False, flatten=flatten)
    if flatten:  # values become part of the page: identical in every viewer, no longer editable
        writer.remove_annotations(subtypes="/Widget")
        del writer._root_object["/AcroForm"]
    return writer


def save(writer: PdfWriter, out: str) -> None:
    with open(out, "wb") as fh:
        writer.write(fh)


def form_text(form_path: str) -> str:
    """The first page's printed text: for revision and year checks."""
    return PdfReader(form_path).pages[0].extract_text() or ""


def check_revision(form_path: str, expected: str) -> None:
    if expected not in form_text(form_path):
        print(f"WARNING: this form isn't the {expected} revision this map was made for; "
              "run --labels and check every box", file=sys.stderr)


def form_year(form_path: str, pattern: str):
    m = re.search(pattern, form_text(form_path))
    return int(m.group(1)) if m else None


def whole_dollars(v: Decimal) -> int:
    return int(v.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def fmt_whole(n: int) -> str:
    return f"{n:,}" if n >= 0 else f"-{-n:,}"
