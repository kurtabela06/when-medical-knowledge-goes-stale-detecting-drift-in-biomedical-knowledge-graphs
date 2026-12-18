# When Medical Knowledge Goes Stale: Detecting Drift in Biomedical Knowledge Graphs

This feasibility pilot asks whether changes between DrugCentral releases can identify
drug–disease assertions worth reviewing in OptimusKG. Exact keys measure record
overlap. Dated evidence and clinical scope determine whether a candidate represents
drift and whether an earlier graph assertion has gone stale.

The workspace provides input validation, source comparison, conditional graph
mapping and synthetic tests. Real-data comparison, mapping and adjudication are
pending. Evidence jurisdiction, verified change count, final reference-set size and
model choice remain open.

## Set up

From the checkout root, use CPython 3.14. Tested on Apple Silicon with Python
3.14.2, PyArrow 26.0.1, pytest 9.2.0 and pg_restore 17.11 from Postgres.app.
Only the PostgreSQL client is needed. See [client setup](pilot/README.md#client-setup).

```sh
python3.14 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m pip install --no-deps --no-build-isolation .
python -m pip check
python -m pytest -q
```

After source edits, reinstall with `python -m pip install --no-deps --no-build-isolation .`.

Open this folder with **File → Open Folder** in VS Code, or use `code .` if its
shell launcher is installed. Install the recommended Python extension. The workspace
defaults to `.venv/bin/python`. If another interpreter was previously selected, use
**Python: Select Interpreter** and choose the local environment. Open **Testing**,
refresh discovery and select **Run All Tests**. In the integrated terminal run
`.venv/bin/python -m pytest -q`. All tests use synthetic inputs offline.

## Project guide

- [Pilot guide](pilot/README.md) covers reproduction, interpretation and review.
- [Input guide](data/README.md) identifies source files and local storage.
- `src/fyp_drift/` implements the CLI. Run `python -m fyp_drift --help`.
- `tests/fixtures/` contains invented COPY data and a tiny custom archive generated
  with pgdumplib 4.0.0. Tests create temporary Parquet files. GitHub Actions runs
  the same suite without access to research data.
- `data/raw/`, `data/interim/` and `data/outputs/` hold private copies, extracts
  and run records. Keep thesis materials, evidence and decisions outside Git.
