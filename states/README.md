# States

Many states take the same W-2 file as SSA, with two kinds of records added. SSA ignores them:

| Record | One for | Laid out by |
|---|---|---|
| `RS` | each employee with wages in the state | SSA, but most states change something |
| `RV` | the whole file: the state's totals | the state alone; some don't use it |

Each state here is a folder with one module, `w2_<state>.py`. The W-2 script finds it by itself:
there's no list to add it to.

| State | Folder | Follows | Accepted by the state? |
|---|---|---|---|
| Idaho | [idaho](idaho/) | EPB00668, October 2, 2025 | Not tried yet |
| Illinois | [illinois](illinois/) | IDR-986, October 2026 | Not tried yet |
| *(yours)* | [_template](_template/) | SSA's layout only | **Untested. It isn't for any real state.** |

## Before you start

Find your state's guide for W-2 files. It's usually on the revenue department's site, under "EFW2",
"W-2 electronic filing" or "Publication 42-007". SSA's own layout is
[Publication 42-007](https://www.ssa.gov/employer/EFW2&EFW2C.htm). Look for these answers:

1. **Does it take an EFW2 file at all?** Some states want another format, or nothing with W-2s. If so,
   the template won't help.
2. **What's different on the `RS` record?** Compare every position with SSA's. Watch for a blank that
   should be zeros, or an account number in another place or padded another way.
3. **Cents or whole dollars?** And if whole, how does it round?
4. **Is there an `RV` record,** and does it stand for a yearly form of its own? Idaho's is Form 967.
5. **What does the state need that SlowBooks doesn't have?** An account number, nearly always. Maybe
   how often you file, or what you paid during the year.
6. **Does it want the SSA file with its records added,** or changes to the other records too? The
   script only adds `RS` and `RV`.

## Make yours

Say it's Oregon:

1. Copy `_template` to `oregon`, and rename its two files `w2_oregon.py` and `test_w2_oregon.py`.
   Folders that start with `_` are skipped, so the template never runs by accident.
2. In `w2_oregon.py`, fill in the part at the top. `CODE` is the state's number in SSA's Appendix F.
3. Work through the places marked `YOUR STATE`. `idaho/w2_idaho.py` shows them filled in.
4. In `test_w2_oregon.py`, change the first lines, then write down what your guide says belongs at each
   position. **Take it from the guide, not from what the script made,** or the test proves nothing.
5. Run the tests, in your folder and in the W-2's:

   ```
   cd states/oregon && ../../.venv/bin/python -m unittest
   cd federal/formw2 && ../../.venv/bin/python -m unittest
   ```

6. Try it with made-up figures: copy `federal/formw2/examples/w2-2026` somewhere, give an employee
   `"work_state": "OR"` and add an `OR` group under `states` in its `inputs.json`. Then run
   `./taxform w2 <that folder> --wage-file`.
7. Upload to the state's test system, if it has one. **Only when the state has accepted a file, fill in
   `TESTED`** with the date and how. Until then, the script tells everyone it hasn't been tried.

## What a module has

| Name | What |
|---|---|
| `STATE`, `NAME`, `CODE` | `"ID"`, `"Idaho"`, `"16"` |
| `UPLOAD` | Where the file goes: `"Idaho's TAP"` |
| `REPORT` | A title for the state's totals on the worksheet |
| `TESTED` | `""`, or when and how the state accepted a file |
| `NEEDS` | The settings to ask for in `inputs.json`, under the state |
| `EACH_YEAR` | Those of them that aren't copied to next year's folder |
| `clean(s)` | Tidy the settings as typed: capitals, amounts |
| `problems(s)` | What's missing or wrong. Anything here stops the file from being written. |
| `employee(c, e, ssn)` | The `RS` record, or `None` if they had no wages there |
| `figures(c, people)` | The state's totals, for the worksheet and `RV` |
| `notes(c, people)` | Things to look at that don't stop the file |
| `total(c, people, year)` | The `RV` record, or `None` if the state has none |

`c` is the company, with the settings in `c["states"]["ID"]`. `e` is an employee.
`efw2.in_state(e, "ID")` gives their `wages` and `tax` for the state. On a record, positions count from
1 as in the guides: `text` fills with spaces after, `number` with zeros before, and `money` writes cents.
A value that doesn't fit stops the script; it's never cut short.

The main README's three rules apply, above all: **made-up data only** in tests and examples.
