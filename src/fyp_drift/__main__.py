"""Stage, validate, compare and map authorised inputs in separate steps."""

import argparse
import json
import platform
import shlex
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import pyarrow

from .graph import check_schema, map_pairs
from .inputs import GRAPH, NEW, OLD, digest, save_json, stage, verify
from .source import archive_header, compare, extract, header, pg_restore


def metadata():
    commit = subprocess.run(["git", "rev-parse", "--verify", "HEAD"], capture_output=True, text=True)
    return {
        "utc": datetime.now(timezone.utc).isoformat(),
        "commit": commit.stdout.strip() or "uncommitted",
        "python": platform.python_version(),
        "pyarrow": pyarrow.__version__,
        "pg_restore": subprocess.check_output([pg_restore(), "--version"], text=True).strip(),
        "command": shlex.join(["python", "-m", "fyp_drift", *sys.argv[1:]]),
    }


def validate(raw):
    with (raw / OLD).open("rb") as stream:
        old_columns = header(stream)
    return {"old_columns": old_columns, "new_columns": archive_header(raw / NEW),
            "graph_string_fields": check_schema(raw)}


def run(args):
    root, action = args.data, args.action
    if action == "stage":
        return {"staged": sorted(stage(args.source, root))}
    raw = root / "raw"
    manifest = verify(root)
    record = {**metadata(), "inputs": manifest}
    if action == "validate":
        record.update(validate(raw))
        save_json(root / "validation.json", record)
        return record
    out = root / "outputs" / args.run
    if action == "compare":
        sql = root / "interim" / args.run / "omop_relationship.sql"
        out.mkdir(parents=True, exist_ok=False)
        extract(raw / NEW, sql)
        result = compare(raw / OLD, sql, out)
        record.update(result, pairs_sha256=digest(out / "pairs.csv"))
        save_json(out / "comparison.json", record)
        return result

    comparison = json.loads((out / "comparison.json").read_text())
    if comparison["inputs"] != manifest or comparison["pairs_sha256"] != digest(out / "pairs.csv"):
        raise ValueError("Inputs or comparison changed. Start a fresh run.")
    if any(manifest[name]["file_id"] != spec[0] for name, spec in GRAPH.items()):
        raise ValueError("Mapping pending: graph files do not match Dataverse 3.2")
    if (out / "mapping.json").exists():
        raise ValueError("Mapping already recorded. Use a new run.")
    result = map_pairs(raw, out)
    record.update(result, verification=args.verified_ids, comparison_commit=comparison["commit"])
    save_json(out / "mapping.json", record)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("stage").add_argument("source", type=Path)
    commands.add_parser("validate")
    for action in ("compare", "map"):
        command = commands.add_parser(action)
        command.add_argument("--run", required=True, help="New comparison name or existing run to map")
        if action == "map":
            command.add_argument("--verified-ids", required=True,
                                 help="Record how identifier comparability was independently verified")
    args = parser.parse_args()
    if hasattr(args, "run") and (not args.run or args.run in {".", ".."} or Path(args.run).name != args.run):
        parser.error("Use a single directory name for --run")
    if args.action == "map" and not args.verified_ids.strip():
        parser.error("Provide the basis for comparable identifiers")
    try:
        print(json.dumps(run(args), indent=2))
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"{args.action} failed: {exc}\n")


if __name__ == "__main__":
    main()
