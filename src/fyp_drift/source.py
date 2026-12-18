"""Parse the text COPY format used by the two DrugCentral snapshots."""

import csv
import re
import subprocess
import shutil
from collections import Counter, defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

COPY_HEADER = re.compile(
    rb'^COPY (?:"public"|public)\.(?:"omop_relationship"|omop_relationship) '
    rb'\(([^)]+)\) FROM stdin;$'
)
REQUIRED = {"struct_id", "snomed_conceptid", "relationship_name", "concept_name"}
IDS = ("struct_id", "snomed_conceptid")


def valid_id(value):
    return isinstance(value, str) and value.isascii() and value.isdigit() and bool(value.strip("0"))


def header(stream):
    for line in stream:
        match = COPY_HEADER.fullmatch(line.rstrip(b"\r\n"))
        if match:
            columns = [col.strip(' "') for col in match[1].decode().split(",")]
            if len(set(columns)) != len(columns) or not REQUIRED.issubset(columns):
                raise ValueError(f"Missing or duplicate COPY columns: {columns}")
            return columns
    raise ValueError("Missing public.omop_relationship COPY header")


def pg_restore():
    found = shutil.which("pg_restore")
    if found:
        return found
    for folder in ("/Applications/Postgres.app/Contents/Versions/latest/bin",
                   "/opt/homebrew/opt/libpq/bin", "/usr/local/opt/libpq/bin"):
        if found := shutil.which("pg_restore", path=folder):
            return found
    raise FileNotFoundError("Install the PostgreSQL client or add pg_restore to PATH")


def restore_args(archive):
    with archive.open("rb") as stream:
        if stream.read(5) != b"PGDMP":
            raise ValueError("Expected a PostgreSQL custom archive")
    listing = subprocess.check_output([pg_restore(), "--list", str(archive)])
    entries = re.findall(rb"^\d+; \d+ \d+ TABLE DATA public omop_relationship ", listing, re.M)
    if len(entries) != 1 or b"Format: CUSTOM" not in listing:
        raise ValueError("Expected exactly one public.omop_relationship custom archive entry")
    return [pg_restore(), "--data-only", "--schema=public", "--table=omop_relationship",
            "--file=-", str(archive)]


def archive_header(archive):
    # Stop at the header. No real data rows are interpreted or retained here.
    with subprocess.Popen(restore_args(archive), stdout=subprocess.PIPE) as proc:
        try:
            return header(proc.stdout)
        finally:
            proc.terminate()


def extract(archive, target):
    args = restore_args(archive)
    target.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=target.parent) as tmp:
        path = Path(tmp) / "extract.sql"
        with path.open("wb") as stream:
            subprocess.run(args, stdout=stream, check=True)
        with path.open("rb") as stream:
            header(stream)
        path.replace(target)


def read_indications(path, audit):
    pairs = defaultdict(set)
    stats = Counter(source_rows=0, indication_rows=0, unusable_ids=0)
    with path.open("rb") as stream, audit.open("w", encoding="utf-8", newline="") as out:
        columns = header(stream)
        writer = csv.DictWriter(out, fieldnames=[*columns, "pair_status"])
        writer.writeheader()
        for line in stream:
            line = line.rstrip(b"\r\n")
            if line == rb"\.":
                break
            values = line.decode().split("\t")
            if len(values) != len(columns):
                raise ValueError("Unexpected COPY field count")
            row = dict(zip(columns, values))
            stats["source_rows"] += 1
            if row["relationship_name"].casefold() != "indication":
                continue
            stats["indication_rows"] += 1
            key = tuple(row[name] for name in IDS)
            if all(map(valid_id, key)):
                status = "duplicate" if key in pairs else "first"
                pairs[key].add(row["concept_name"])
            else:
                status = "unusable"
                stats["unusable_ids"] += 1
            writer.writerow({**row, "pair_status": status})
        else:
            raise ValueError("Unterminated COPY block")
    if not pairs:
        raise ValueError("No usable indication pairs. Check source scope and identifiers.")
    stats["unique_pairs"] = len(pairs)
    stats["duplicate_rows_by_pair"] = stats["indication_rows"] - stats["unusable_ids"] - len(pairs)
    return pairs, stats


def compare(old_sql, new_sql, out):
    old, old_stats = read_indications(old_sql, out / "old_rows.csv")
    new, new_stats = read_indications(new_sql, out / "new_rows.csv")
    groups = {
        "old_only": old.keys() - new.keys(),
        "new_only": new.keys() - old.keys(),
        "in_both": old.keys() & new.keys(),
    }
    with (out / "pairs.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["release_status", *IDS, "old_concept_names", "new_concept_names"])
        for label, keys in groups.items():
            for key in sorted(keys):
                writer.writerow([label, *key, " | ".join(sorted(old.get(key, ()))),
                                 " | ".join(sorted(new.get(key, ())))])
    return {"old": old_stats, "new": new_stats,
            "unique_pairs_by_status": {label: len(keys) for label, keys in groups.items()}}
