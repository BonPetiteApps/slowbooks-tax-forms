"""The folder each filing has: reading and writing its files, and what the forms'
commands share."""
import hashlib
import json
import pathlib
import re
import subprocess
import sys
from decimal import Decimal

ROOT = pathlib.Path(__file__).resolve().parents[1]
FILINGS = ROOT / "filings"


def load(path: pathlib.Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"), parse_float=Decimal)
    except (OSError, ValueError) as e:
        sys.exit(f"{path}: can't read it as JSON ({e})")
    if not isinstance(data, dict):
        sys.exit(f"{path}: it should be one group, {{ ... }}")
    return data


def write_json(path: pathlib.Path, data: dict) -> None:
    out = json.dumps(data, indent=2, default=str, ensure_ascii=False)
    # a list of names on one line, as you'd write it
    out = re.sub(r'\[\s+("(?:[^"\\]|\\.)*"(?:,\s+"(?:[^"\\]|\\.)*")*)\s+\]',
                 lambda m: "[" + re.sub(r'",\n\s+"', '", "', m[1]) + "]", out)
    path.write_text(out + "\n", encoding="utf-8")


def short(path: pathlib.Path) -> str:
    """The path as you'd type it from where you are."""
    try:
        return str(path.resolve().relative_to(pathlib.Path.cwd()))
    except ValueError:
        return str(path)


def set_aside(path: pathlib.Path) -> bool:
    """Keep the one before as ...-previous, one back."""
    if not path.exists():
        return False
    path.replace(path.with_name(f"{path.stem}-previous{path.suffix}"))
    return True


def blank_form(folder: pathlib.Path, name: str, given: str | None) -> pathlib.Path:
    """The form to fill: the one given, else the one this folder was filled on
    before, else the downloaded one."""
    kept = folder / f"{name}-blank.pdf"
    return pathlib.Path(given) if given else kept if kept.exists() else ROOT / "forms" / f"{name}.pdf"


def fingerprint(path: pathlib.Path) -> str:
    return f"sha256 {hashlib.sha256(path.read_bytes()).hexdigest()[:16]}"


def older(data: dict, version: str) -> bool:
    """Whether the SlowBooks these figures were read from is before this version.
    One that didn't say isn't."""
    have, want = ([int(n) for n in re.findall(r"\d+", str(v or ""))[:3]] for v in (data.get("slowbooks_version"), version))
    return bool(have) and have < want


def script_version() -> str:
    try:
        r = subprocess.run(["git", "-C", str(ROOT), "describe", "--always", "--dirty"],
                           capture_output=True, text=True)
        return r.stdout.strip() or "unknown"
    except OSError:
        return "unknown"
