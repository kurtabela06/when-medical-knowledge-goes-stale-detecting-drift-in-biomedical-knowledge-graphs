"""Orchestrate the numbered pilots from the checkout root."""

import argparse, json, subprocess, sys, time
from pathlib import Path
from fyp_drift.inputs import digest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("downloads", type=Path)
    parser.add_argument(
        "--fetch",
        action="store_true",
        help="Retrieve missing public regulator and label/trial/publication records",
    )
    args = parser.parse_args()
    out = Path("data/extended")
    out.mkdir(parents=True, exist_ok=True)
    reg = Path("data/outputs/pilot-03")
    reg.mkdir(parents=True, exist_ok=True)
    times = {}

    def run(*cmd):
        t = time.monotonic()
        subprocess.run([sys.executable, *cmd], check=True)
        times[str(cmd[0])] = round(time.monotonic() - t, 2)

    sources = json.loads(Path("pilot/sources.json").read_text())
    for key, spec in sources.items():
        if not key.startswith("regulatory/"):
            continue
        p = reg / Path(key).name
        if not p.exists() and args.fetch:
            tmp = p.with_suffix(".partial")
            subprocess.run(
                [
                    "curl",
                    "-fsSL",
                    "--retry",
                    "2",
                    "--max-time",
                    "180",
                    "-o",
                    str(tmp),
                    spec["url"],
                ],
                check=True,
            )
            tmp.replace(p)
        if not p.is_file():
            raise FileNotFoundError(p)
    if not Path("data/manifest.json").exists():
        run("-m", "fyp_drift", "stage", args.downloads / "AlreadyDownloaded")
    run("pilot/inventory.py", args.downloads)
    actual = json.loads((out / "inputs.json").read_text())
    differences = sorted(k for k, v in sources.items() if v["sha256"] != actual.get(k))
    if differences:
        raise ValueError(f"Input drift. Obtain original snapshots for {differences}")
    one = Path("data/outputs/pilot-01")
    if not (one / "comparison.json").exists():
        run("-m", "fyp_drift", "compare", "--run", "pilot-01")
    if not (one / "mapping.json").exists():
        run(
            "-m",
            "fyp_drift",
            "map",
            "--run",
            "pilot-01",
            "--verified-ids",
            "DrugCentral structure and SNOMED concept keys on source-tagged indication edges only",
        )
    expected = json.loads(Path("pilot/baseline.json").read_text())
    for f, sha in expected.items():
        if digest(one / f) != sha:
            raise ValueError("Pilot 01 output mismatch: " + f)
    for job in ["extract_history", "longitudinal", "regulators", "labels"]:
        run("pilot/" + job + ".py", args.downloads)
    run("pilot/evidence.py", *(["--fetch"] if args.fetch else []))
    run("pilot/report.py")
    (out / "seconds.json").write_text(json.dumps(times, indent=2))
    print(times)
    locks = json.loads(Path("pilot/replay.json").read_text())
    changed = [name for name, sha in locks.items() if digest(out / name) != sha]
    if changed:
        raise ValueError(
            f"Different evidence or outputs on replay: {changed}. Compare with the archived cache."
        )
    print("All pinned pilot outputs verified.")


if __name__ == "__main__":
    main()
