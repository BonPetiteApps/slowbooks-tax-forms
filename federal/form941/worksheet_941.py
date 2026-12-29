"""The worksheet saved beside each filled 941: every line, what was put on the form
and where it came from."""
from decimal import Decimal

import fill_941 as f

SAYS = {"5b1": "tips", "5b": "tips", "5f": "tip notices", "8": "sick pay", "9": "tips and life insurance",
        "11": "research credit"}
FORMULA = {"10": "lines 6 + 7 + 8 + 9", "12": "line 10 - line 11", "14": "line 12 - line 13, if more than zero",
           "15": "line 13 - line 12, if more than zero"}


def rows(data: dict, inp: dict, vals: dict) -> list[tuple[str, str, str]]:
    inp = f.tidy(inp)
    lines = inp.get("lines", {})

    def shown(fields):
        return ".".join(vals[x] for x in fields) if fields[0] in vals else "(blank)"

    def source(k):
        if k == "13":
            return "inputs.json: deposits" if "deposits" in inp else "not given: taken as zero"
        if k in f.WORKED_OUT:
            return FORMULA[k]
        if k in lines:
            was = f.FROM_SLOWBOOKS.get(k)
            return f'inputs.json: lines "{k}"' + (f" (SlowBooks {was} is {data['form'][was]})" if was else "")
        if k in FORMULA:
            return FORMULA[k]
        if k in f.FROM_SLOWBOOKS:
            return f"SlowBooks: {f.FROM_SLOWBOOKS[k]}"
        return f"not in SlowBooks' figures ({SAYS[k]}); add under lines if you have any"

    out = [("1", vals.get(f.TEXT["line1"][0], "(blank)"),
            'inputs.json: lines "1"' if "1" in lines else "pay runs marked * below" if data.get("pay_runs") else "SlowBooks: line_1_employees")]
    out += [(k, shown(fields), source(k)) for k, fields in f.AMOUNT_FIELDS.items()]
    if f.MONTH_FIELDS["16tot"][0] in vals:
        for i in (1, 2, 3):
            k = f"16m{i}"
            out.append((k, shown(f.MONTH_FIELDS[k]), f'inputs.json: lines "{k}"' if k in lines else
                        "pay runs below, by pay date" if data.get("pay_runs") else "SlowBooks: month_liability"))
        out.append(("16 total", shown(f.MONTH_FIELDS["16tot"]), "the three months"))
    ticked = [k for k, (field, _) in f.CHECKS.items() if field in vals and vals[field] == f.CHECKS[k][1]]
    out.append(("ticked", ", ".join(ticked), "quarter: the figures; the rest: inputs.json, or see the checks"))
    return out


def texts(vals: dict) -> list[tuple[str, str]]:
    """The names and addresses on the form, by what inputs.json calls them."""
    out = [("company.ein", "-".join(vals[f.TEXT[k][0]] for k in ("ein2", "ein7") if f.TEXT[k][0] in vals))]
    names = {**f.TEXT_LABELS, "state": "company.state", "zip": "company.zip", "designee_pin": "designee.pin"}
    out += [(label, vals.get(f.TEXT[k][0], "")) for k, label in names.items()
            if k not in ("ein7", "line1") and not k.startswith("v_")]
    return [(k, v or "(blank)") for k, v in out]


def text(data: dict, inp: dict, vals: dict, about: list[tuple[str, str]], warn: list[str]) -> str:
    form = data["form"]
    day = f"{form['year']}-{int(form['quarter']) * 3:02d}-12"
    out = [f"Form 941 worksheet, {form['year']} Q{form['quarter']}", ""]
    out += [f"{k + ':':<18}{v}" for k, v in about]
    out += ["", f"{'Line':<9}{'On the form':>14}   Where it came from"]
    out += [f"{k:<9}{v:>14}   {s}" if k != "ticked" else f"{k:<9}{v}  ({s})"
            for k, v, s in rows(data, inp, vals)]
    out += ["", "From inputs.json"] + [f"{k:<18}{v}" for k, v in texts(vals)]
    if data.get("pay_runs"):  # read by an earlier version of this script
        out += pay_runs(data["pay_runs"], day)
    out += ["", "Checks"] + ([f"- {w}" for w in warn] or ["- none"])
    return "\n".join(out) + "\n"


def pay_runs(runs: list[dict], day: str) -> list[str]:
    out = ["", "Pay runs (* the pay period includes the 12th, for line 1; only runs paid in the quarter count on line 16)",
           f"{'Run':<6}{'Period':<25}{'Paid':<12}{'Federal':>11}{'Soc. Sec.':>11}{'Medicare':>11}{'Total':>11}"]
    for r in runs:
        star = "*" if r["period_start"] <= day <= r["period_end"] else ""
        ss = Decimal(r["ss_tax"]) + Decimal(r["employer_ss_tax"])
        med = Decimal(r["medicare_tax"]) + Decimal(r["employer_medicare_tax"])
        out.append(f"{str(r['id']) + star:<6}{r['period_start'] + ' to ' + r['period_end']:<25}{r['pay_date']:<12}"
                   f"{Decimal(r['federal_tax']):>11,.2f}{ss:>11,.2f}{med:>11,.2f}{Decimal(r['total']):>11,.2f}"
                   + ("" if r["in_quarter"] else "  paid in another quarter"))
    return out
