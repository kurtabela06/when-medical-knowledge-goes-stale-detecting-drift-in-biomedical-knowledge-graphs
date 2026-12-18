# Reproduce pilots 01–13

Run from the checkout root. [Set up the environment](README.md#environment)
first. Use Python 3.14.2, the pinned dependencies, pg_restore 17.11, curl,
an English date locale and a POSIX filesystem. No database server or GPU is
required. See the [archived counts](metrics.json) and [interpretation](FINDINGS.md).

## Inputs

[Source URLs, required names and SHA-256 digests](sources.json) identify the
35 inputs. Keep the 21 additional downloads together outside Git, retaining
compressed files. Use this layout under a directory of your choice.

| Directory | Files |
|---|---|
| AlreadyDownloaded | Five original inputs listed under raw in the manifest. Decompress only the November 2023 SQL input. Skip if staged already. |
| DrugCentral | Eight .sql.gz exports |
| DailyMed | Six human prescription ZIP parts, metadata and RxNorm ZIPs |
| MONDO | Two .obo files named by release date as in the manifest |
| FDA/OrangeBook | One ZIP |
| FDA/PurpleBook | October 2023 and August 2026 CSVs |

The remaining nine regulatory files belong in `data/outputs/pilot-03/` with the
names after `regulatory/` in the manifest. The fetch option retrieves missing
files there. Official feeds can change even at the same URL. Exact historical
replay requires the original bytes. A new clone alone cannot recover retired
files. Do not silently substitute current releases for frozen inputs.

## First run and offline replay

```sh
source .venv/bin/activate
export LC_ALL=C
python -m pytest -q
python pilot/run.py "$HOME/Downloads/FYP-Pilot-Data" --fetch
```

The fetch option also requests histories and archived SPL versions from
[DailyMed](https://dailymed.nlm.nih.gov/dailymed/app-support-web-services.cfm),
and search results from [ClinicalTrials.gov](https://clinicaltrials.gov/data-api/about-api)
and [Europe PMC](https://europepmc.org/RestfulWebService). It sends public
identifiers and drug/condition queries only. Keep the originals, the regulatory
files and `data/extended/evidence/` privately for offline replay. Run without
the flag to use local inputs exclusively.

```sh
python pilot/run.py "$HOME/Downloads/FYP-Pilot-Data"
```

For offline reproduction in a clean checkout, copy the private regulator and
evidence directories to their corresponding paths first. The runner stages
the five original inputs if needed, verifies input hashes and ZIP integrity,
creates or checks Pilot 01, reads the SQL COPY blocks without executing SQL,
and regenerates the screening tables. [Baseline](baseline.json) and
[replay](replay.json) hashes detect changes to the comparison, evidence cache
and derived outputs. Even updated API metadata can break byte-level replay.
If the check fails, inspect the reported files and obtain the pinned snapshot.
A refreshed cohort requires separate validation. Do not update the locks solely
to make a run pass.

## Outputs and interpretation

Files under `data/extended/` are regenerated. Copy any manual annotations
elsewhere before rerunning. Use a separate label file keyed by endpoint IDs.
The replay produces local runtime by stage in seconds.json. Network time on a
cold cache differs. No paid LLM or adjudication service is called.

| Code | Pilots | Local outputs |
|---|---|---|
| fyp_drift CLI | 01 | data/outputs/pilot-01/pairs.csv and mapping.csv |
| extract_history.py, longitudinal.py | 05, 07–10 | Extracts, deltas.csv, loss_review.csv, additions.csv, ontology.csv, conflicts.csv, source.json |
| regulators.py | 02, 03, 06, 12 | events.csv, priority.csv, regulators.json |
| labels.py, evidence.py | 04, 11 | sets.json, labels.json, trials.json, literature.json, evidence/ |
| report.py | 13 | queue.csv, metrics.json, evidence_hashes.json |

Use the aggregate counts for feasibility only. The queue contains no reference
labels and omits new pairs with no existing graph edge. Human review must check
the dated indication scope, jurisdiction, coverage and intervening approvals.
Keep raw decisions independent of the predictions. Split by drug or event before
tuning to prevent related cases leaking across evaluation sets.
