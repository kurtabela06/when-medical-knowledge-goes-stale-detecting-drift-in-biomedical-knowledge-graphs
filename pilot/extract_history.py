"""Extract only tabular COPY data, without executing SQL."""

from pathlib import Path
import gzip, re, sys, subprocess
from concurrent.futures import ThreadPoolExecutor
from fyp_drift.source import restore_args

OUT = Path("data/extended")


def extract(path):
    name = OUT / (path.name + ".tsv")
    if path.suffix == ".pgdump":
        with subprocess.Popen(restore_args(path), stdout=subprocess.PIPE) as p:
            collect(p.stdout, name)
            if p.wait():
                raise RuntimeError(path)
    else:
        with (gzip.open if path.suffix == ".gz" else open)(path, "rb") as stream:
            collect(stream, name)


def collect(stream, name):
    tmp = name.with_suffix(".partial")
    for line in stream:
        if not line.startswith(b"COPY "):
            continue
        match = re.fullmatch(
            rb"COPY (?:public\.)?omop_relationship \((.*)\) FROM stdin;",
            line.strip().replace(b'"', b""),
        )
        if not match:
            continue
        print(name, match[1], flush=True)
        with tmp.open("wb") as target:
            target.write(match[1].replace(b", ", b"\t") + b"\n")
            for row in stream:
                if row.rstrip() == rb"\.":
                    break
                target.write(row)
            else:
                raise ValueError("Incomplete COPY")
        tmp.replace(name)
        return
    raise ValueError(f"No omop_relationship in {name}")


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(4) as pool:
        list(
            pool.map(
                extract,
                sorted(Path(sys.argv[1]).glob("DrugCentral/*.gz"))
                + sorted(Path("data/raw").glob("*.sql"))
                + sorted(Path("data/raw").glob("*.pgdump")),
            )
        )
