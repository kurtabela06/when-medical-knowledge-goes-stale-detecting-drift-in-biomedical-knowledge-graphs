"""Use current bulk metadata for discovery only. Identify sets in prescription parts."""

import csv, sys, json, zipfile, io, re
from pathlib import Path
import pyarrow.parquet as pq


def table(path):
    with zipfile.ZipFile(path) as z:
        key = next(
            k for k in z.namelist() if k.endswith(".txt") and "README" not in k.upper()
        )
        with z.open(key) as data:
            yield from csv.DictReader(
                io.TextIOWrapper(data, encoding="utf-8-sig", errors="replace"),
                delimiter="|",
            )


def discover(base):
    root = Path("data/extended")
    ids = {
        a
        for r in csv.DictReader(open("data/outputs/pilot-01/mapping.csv"))
        for a, b in json.loads(r["graph_edges"])
    }
    drugs = {
        r["properties"]["name"].lower()
        for r in pq.read_table(
            "data/raw/drug.parquet", columns=["id", "properties"]
        ).to_pylist()
        if r["id"] in ids
    }
    rx = set()
    for p in sorted(base.glob("*human_rx*zip")):
        with zipfile.ZipFile(p) as z:
            rx.update(
                m[1].lower()
                for k in z.namelist()
                if (m := re.search(r"([a-fA-F0-9-]{36})\.zip$", k))
            )
    codes = {
        r["SETID"].lower() for r in table(base / "rxnorm_mappings.zip") if r["RXCUI"]
    }
    found = {}
    for r in table(base / "dm_spl_zip_files_meta_data.zip"):
        sid = r["SETID"].lower()
        if sid not in rx:
            continue
        m = re.search(r"\(([^()]+)\)", r["TITLE"].lower())
        if not m:
            continue
        name = re.sub(r"-[a-z]{4}$", "", m[1]) if m[1] not in drugs else m[1]
        if name in drugs:
            found[sid] = [name, int(r["SPL_VERSION"]), r["TITLE"].split(" (")[0]]
    result = {
        "bulk_sets": len(rx),
        "with_rxnorm": len(rx & codes),
        "matched_sets": len(found),
        "matched_names": len({v[0] for v in found.values()}),
    }
    (root / "sets.json").write_text(json.dumps(found, sort_keys=True))
    (root / "bulk.json").write_text(json.dumps(result))
    print(result)


if __name__ == "__main__":
    discover(Path(sys.argv[1]) / "DailyMed")
