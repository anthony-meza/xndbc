# How to write code in this repository

xndbc is read by scientists and by NDBC staff. Write code they can read in one
sitting. These rules are the default for every change, across the whole source,
and they apply on the first draft.

## Before writing any code, ask

1. **What is the ordinary case?** Write it plainly. Add a line only where a real
   NDBC file breaks it. Do not treat every case as equal: most NDBC files are
   plain tables, so the plain table is the `else`, and the exceptions are named.
2. **What does pandas, xarray or numpy already do here?** Use it. Examples that
   belong in this code: `read_csv` options, `melt`, `stack`, `str.extract`,
   `ffill`, `replace`, `groupby().first()`, `merge`, `MultiIndex.from_product`,
   `to_xarray`, `xr.concat`, `reindex`.
3. **Does each line state a step of the science?** If a line exists to serve
   the code's own structure, remove it.

## Do not write

- Hand-built loops or string handling where a pandas or xarray call exists.
- Lookup tables of functions, option flags, pass-through wrappers, uniform
  signatures with unused arguments, or layers of helpers.
- Fallbacks or checks for situations a user would not meet (outages, argument
  range checks, auto-detection, support for old package versions).
- Options that duplicate another function. One function does one job.
- Anything a user can do in one or two lines of xarray or pandas. Show it in a
  notebook only if a user would want it.
- Code compressed to lower a line count.

"Less software engineering" does not mean "more manual". It means neither
hand-rolled code nor engineering machinery.

## Layout

Follow this model, which is the header reader in `ndbc_files.py`:

```python
# Separate headers and observations
header, rows = [], []

for line in map(str.strip, text.splitlines()):
    if not line:
        continue
    if line[0].isdigit():
        rows.append(line)
    else:
        header.append(line.lstrip("#").split())

# Extract column names and units
date_names = [n for n in header[0] if n in DATE_COLUMNS]
names = [n.upper() for n in header[0] if n not in DATE_COLUMNS]
```

- A plain loop where it is clearest.
- One-line heading comments, blank lines between ideas, one idea per line.
- Comments state an NDBC rule and, where useful, its source. Keep them short.

## Names and conventions

- NDBC's own words: ADCP and expanded ADCP format, standard meteorological
  data, continuous winds data, spectral wave density, data type, historical
  files, realtime files, station table. Sources: the NDBC Web Data Guide and
  https://www.ndbc.noaa.gov/faq/measdes.shtml.
- No software jargon in names, messages or docs (catalog, fetch as a verb for
  internals, payload, provenance, container, frame, feed, layout).
- `df` for a pandas DataFrame, `ds` for an xarray Dataset.
- Private functions start with an underscore. File names say what the file does.
- Short helpers come near the top of a file, and the long function that uses
  them comes last.
- Imports at the top of the file, never inside a function.
- f-strings, keyword arguments and named columns.
- Plain text steps (`split`, `replace`, `removesuffix`) instead of regular
  expressions. Show an example of the text in a comment beside them.
- `@cache` for results kept for the session.
- NumPy-style docstrings with Parameters and Returns on every function that
  takes arguments, public or private. Do not shorten them to save lines.
- Lines of at most 100 characters.
- Write for the package versions required in `pyproject.toml` only.

## Where things are

- `__init__.py` is the table of contents. Keep its list of files current.
- One file per question a reader has: `stations.py` (which stations exist),
  `observations.py` (historical or realtime observations), `ndbc_files.py` (download one file
  and turn it into a dataset), `ndbc.yaml` (what NDBC says about its data).
- `settings.py` loads `ndbc.yaml` and sets the saved-files folder. `accessor.py`
  holds `ds.ndbc`.
- A function used from another file has no underscore. A file never calls
  another file's underscore names.
- Do not keep a file layout out of habit. If a file does two jobs, split it.

## Data rules

- A special rule for NDBC's files stays only if an NDBC page states it, and the
  code or YAML quotes that page next to the rule. A rule about how old files
  are written (two-digit years, `HH`) names an example file. Do not repair
  values NDBC's pages do not describe (`####`, impossible dates): the file is
  reported as failed.
- Do not guess: no pairing by order, no sniffing the text to learn what the
  caller already knows.
- Do not count characters or positions (`[:-5]`, `[-1]`). Split on something NDBC
  writes, and name the pieces at once.
- You decide. Do not hand the user a list of open issues; choose, do it, and
  say what you chose and why in one line each.

- Read NDBC's text files only. Do not use NDBC's NetCDF or THREDDS copies, as a
  source or as a test.
- Every fact about NDBC lives in `src/xndbc/ndbc.yaml`: addresses, date columns,
  text for missing values, dimensions, station fields, data types and variables.
  Python holds the steps.
- Each variable is listed once. Where a data type uses the name differently, only
  the difference is written, under that data type's name.

## Reporting a change

- Apply a correction to the whole source, not only the function it was raised on.
- Verify against real NDBC files, then say plainly what passed and what was
  not run.
- Report size as one picture for the whole source: code lines, tokens, decision
  points and longest function. Docstrings, comments and the facts in
  `ndbc.yaml` do not count toward code size. Do not report a
  documentation cut as a code cut.
- Do not commit unless asked.
