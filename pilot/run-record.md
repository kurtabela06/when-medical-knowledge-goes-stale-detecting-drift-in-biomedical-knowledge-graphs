# Private run record

Copy into the ignored run directory before filling in any details.

- Run ID, UTC time and reviewer
- Code commit, clean working tree check and exact commands
- Python, PyArrow, pytest, pg_restore and platform versions
- Input filenames, source URLs, dates, file IDs, sizes and SHA-256 from the manifest
- Graph build and source snapshot dates, unknowns and evidence
- COPY columns, Arrow field types and verified identifier namespaces
- Local paths to validation, comparison, mapping and review files
- Deviations, errors and reasons for any pending stage

## Counts and denominators

| Source | Table rows | Indication rows | Unusable IDs | Usable rows | Duplicate rows | Unique keys |
| --- | --- | --- | --- | --- | --- | --- |
| Earlier | | | | | | |
| Later | | | | | | |

| Group | Unique keys | Zero matches | One match | Multiple matches |
| --- | --- | --- | --- | --- |
| Old only | | | | |
| New only | | | | |
| In both | | | | |

Record graph edges scanned, missing assertions, qualifying assertions by edge,
missing or partial comparable IDs, sampling rule and reviewed fraction.

## Case record

Duplicate this section for each candidate.

- Raw key, labels, endpoint IDs, provenance and conflicts
- Remapping checks and clinical scope
- Earlier and later evidence, dates, citations and jurisdiction if established
- Graph assertion date and continued activity
- Outcome (documented change / discrepancy / unresolved), rationale and uncertainty
- Drift and staleness assessed separately, with remaining questions
