# Authorised inputs

Keep downloaded files outside this checkout. Only this guide is tracked under `data/`.
Do not publish databases, derived records, case evidence or outputs. Check each source's
licence and obtain explicit permission before any redistribution.

| File to stage | Source and release | Format |
| --- | --- | --- |
| `drugcentral.dump.11012023.sql` | [DrugCentral archive](https://unmtid-shinyapps.net/download/), 1 November 2023 | Decompressed PostgreSQL plain SQL |
| `Drugcentral_2026-09-25.pgdump` | [DrugCentral download](https://www.drugcentral.org/download), 25 September 2026 | PostgreSQL custom archive |
| `drug_disease.parquet` | [Dataverse file 14220904](https://dataverse.harvard.edu/file.xhtml?fileId=14220904), edges | Parquet |
| `disease.parquet` | [Dataverse file 14220892](https://dataverse.harvard.edu/file.xhtml?fileId=14220892), nodes | Parquet |
| `drug.parquet` | [Dataverse file 14220910](https://dataverse.harvard.edu/file.xhtml?fileId=14220910), nodes | Parquet for review |

Use [OptimusKG on Harvard Dataverse, version 3.2](https://dataverse.harvard.edu/dataset.xhtml?persistentId=doi:10.7910/DVN/IYNGEV&version=3.2)
published 9 September 2026. A catalogue version identifies this set of files.
The graph build date and underlying DrugCentral snapshot remain unverified.
The newer DrugCentral filename and download page identify the September 25 release.
The archive creation timestamp is September 27. Keep both dates distinct.

With all five files in one source directory, run from the project root after
[environment setup](../README.md). If only the gzip file is available, first run
`gzip -dk "$HOME/Downloads/drugcentral.dump.11012023.sql.gz"` once.

```sh
python -m fyp_drift stage "$HOME/Downloads"
python -m fyp_drift validate
```

Staging copies files to `data/raw/`, checks byte counts and SHA-256 against the
originals, and records release labels, URLs, filenames, sizes and digests in
`data/manifest.json`. DrugCentral release labels assume the named downloads.
For graph files the published byte counts and MD5 checksums verify the catalogue
entries offline. An unknown graph file leaves its version and file ID pending and
blocks mapping. Staging refuses to overwrite different copies.

Keep `data/validation.json`, `data/interim/`, `data/outputs/` and all notes private.
Use a fresh ignored subdirectory for a different input set, e.g.
`python -m fyp_drift --data data/replication stage "$HOME/Downloads"`.
Use that same global option before every subsequent subcommand.
