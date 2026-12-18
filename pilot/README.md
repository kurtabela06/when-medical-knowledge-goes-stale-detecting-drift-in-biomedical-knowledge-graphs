# Reproduce the feasibility pilot

This page describes the original comparison and graph mapping. See the
[extended guide](EXTENDED.md) for all 13 pilots and [findings](FINDINGS.md)
for interpretation. The extended runner can also build the original comparison.

## Environment

Use an authorised clone URL from GitHub's **Code** menu. In a new terminal with
Git and CPython 3.14.2 installed, run the following in a parent directory.

```sh
printf 'Paste the repository clone URL without credentials: '
read -r REPO_URL
git clone "$REPO_URL" fyp-drift
cd fyp-drift
python3.14 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m pip install --no-deps --no-build-isolation .
python -m pip check
python --version
git rev-parse HEAD
```

Use the checkout root and activated environment throughout. In a new terminal,
repeat `source .venv/bin/activate`. After changing source or switching commits,
repeat the package installation before running any commands.

## Client setup

Use a PostgreSQL client compatible with custom archive format 1.15 (tested with
pg_restore 17.11). No server or database credentials are required. On macOS, if
Postgres.app is installed, expose its tools in this terminal.

```sh
export PATH="/Applications/Postgres.app/Contents/Versions/latest/bin:$PATH"
command -v pg_restore
pg_restore --version
```

If missing, install only the client with `brew install libpq` and run
`export PATH="$(brew --prefix libpq)/bin:$PATH"`. On Ubuntu 24.04 use
`sudo apt-get install postgresql-client-16`. Confirm the version above.
The CLI checks PATH, then the standard Postgres.app and Homebrew client locations.

## Offline checks

```sh
python -m pytest -q
python -m pytest -q tests/test_pilot.py::test_cli_smoke
```

The smoke test invokes the CLI in a temporary directory, validates both dump
formats, compares invented records and checks refusal of unpinned mapping.
The synthetic source split is three old-only, one new-only and one shared.
The separate pinned fixture test exercises all three graph outcomes.

## 1. Stage and validate

Obtain authorised copies from the [older DrugCentral archive](https://unmtid-shinyapps.net/download/),
[DrugCentral download page](https://www.drugcentral.org/download) and
[OptimusKG Dataverse dataset](https://doi.org/10.7910/DVN/IYNGEV).
Follow the [file list and decompression instructions](../data/README.md).
Point the stage command at the directory containing all five inputs. Skip staging
when resuming a verified workspace with its local manifest.

```sh
python -m fyp_drift stage "$HOME/Downloads"
python -m fyp_drift validate
```

Validation rehashes the inputs against `data/manifest.json`, reads the old SQL
stream up to its COPY header, inspects the archive table list and checks the
selected COPY header. It checks Parquet footer types without reading graph rows.
See `data/validation.json` for the expected fields, input fingerprints and versions.
Stop and resolve mismatches before interpreting any results. Archive metadata
alone cannot establish that every row is readable.

## 2. Compare source releases

Use a new run name for each comparison. On this first run use the example below.
The program rejects existing output directories. If a run fails, retain partial
files for diagnosis and use a new name. Only a completed comparison JSON marks
a successful run.

```sh
python -m fyp_drift compare --run pilot-01
cat data/outputs/pilot-01/comparison.json
```

The program verifies the inputs again. It lists the custom archive, then uses
`pg_restore --data-only --schema=public --table=omop_relationship --file=-`
with the archive path to write `data/interim/pilot-01/omop_relationship.sql`.
The parser reads this text and the earlier plain SQL directly. Never execute
the emitted SQL. It expects one UTF-8, tab-delimited text COPY block per input,
with a terminator. Keep raw COPY escapes, including the null marker `\N`.

Each release contributes rows with `relationship_name` equal to `indication`
ignoring case. Compare literal positive ASCII digit strings for
`struct_id` and `snomed_conceptid`. Leading zeroes remain significant. Labels
are descriptive only. Repeated keys collapse to a single pair for comparison.

| Local file under `data/outputs/pilot-01/` | Interpretation |
| --- | --- |
| `old_rows.csv`, `new_rows.csv` | All original indication fields, including `concept_name`, with first, duplicate or unusable status |
| `pairs.csv` | One row per union key with `old_only`, `new_only` or `in_both` and the labels from each release |
| `comparison.json` | Command, code commit, inputs, software versions, per-release counts, group sizes and pair file SHA-256 |
| `mapping.csv` | After mapping, pair rows with match category and distinct endpoint pairs as JSON |
| `mapping.json` | After mapping, verification note, provenance and ID coverage, match counts and run metadata |

For each release, divide indication rows by all source table rows to describe
filtering. Report unusable rows against indication rows and duplicates against
usable rows. Usable rows minus duplicates equals unique pairs. Old-only plus
shared recovers the old unique total. New-only plus shared recovers the new total.
An exact shared key establishes record overlap only. Inspect labels, missing IDs,
scope differences and remapping before making any claim about change.

## 3. Map only after verifying identifiers

Check the [OptimusKG edge schema](https://optimuskg.ai/docs/graph-schema/edges),
the pinned version's provenance and representative IDs in the authorised files.
Confirm that edge `properties.structure_id` refers to DrugCentral structures
and disease `properties.snomed_concept_ids` uses compatible SNOMED concept
identifiers. Check term versions, prefixes, retired concepts and one-to-many
crosswalks. Consult drug nodes for identity review. Record the evidence privately.
If uncertain, leave mapping pending. A schema check cannot verify semantic equivalence.

```sh
printf 'Describe the verified namespaces and supporting evidence: '
read -r ID_EVIDENCE
python -m fyp_drift map --run pilot-01 --verified-ids "$ID_EVIDENCE"
cat data/outputs/pilot-01/mapping.json
```

Mapping checks the manifest, pinned graph, prior comparison and pair file digest.
It requires a single assertion in `properties.relation_assertions` carrying both
DrugCentral as source and indication as relation. A representative edge label or
name match is insufficient. Exactly one endpoint must identify a disease.
A DrugCentral assertion can use the source token `DRUG_CENTRAL`. Graph SNOMED
strings exported with a terminal `.0` are compared as digit strings when the
integer is below the exact-integer limit for binary64. The raw Parquet is preserved.
A multicode node contributes each comparable ID. Count distinct ordered endpoint
pairs per key, keeping zero, one and multiple matches separate within each source
group. Their denominator is the group's unique key count. Check missing assertion
counts against all edges, and missing or partial identifier counts against
DrugCentral indication edges. A zero match can reflect incomplete coverage.
Unexpected types, unavailable comparable keys or changed identifiers require
investigation before using the mapping.

## 4. Review cases privately

```sh
cp -n pilot/run-record.md data/outputs/pilot-01/run-record.md
```

Start with a handful of old-only rows with one exact match. Check remapped or
retired identifiers, duplicate assertions, opposing source assertions, indication
wording, route, population, dose and timing. Establish graph timing and whether
the assertion remained active. Verify dated evidence on both sides of any
suspected change and record jurisdiction only when supported.

Drift means a change in evidence support or scope. Staleness requires an earlier
graph assertion to remain active after that change. Disappearance is a candidate
for review. Classify each case as documented change, discrepancy or unresolved.
Record staleness separately. Keep ambiguous cases visible. This feasibility
exercise leaves evidence controls, adjudication and classifier evaluation for
later work.
