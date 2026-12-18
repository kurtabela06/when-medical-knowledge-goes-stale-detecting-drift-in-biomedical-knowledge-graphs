"""Fingerprint only the named public inputs. Fail on missing or ambiguous files."""

import hashlib, json, sys
from pathlib import Path
from zipfile import ZipFile


def required(base):
    for group, pattern, count in [
        ("DrugCentral", "*.sql.gz", 8),
        ("DailyMed", "*.zip", 8),
        ("MONDO", "*.obo", 2),
        ("FDA/OrangeBook", "*.zip", 1),
        ("FDA/PurpleBook", "*.csv", 2),
    ]:
        files = sorted((base / group).glob(pattern))
        if len(files) != count:
            raise ValueError(f"Expected {count} in {group}")
        for file in files:
            yield str(file.relative_to(base)), file
    for f in sorted(Path("data/raw").glob("*")):
        if f.suffix in {".sql", ".pgdump", ".parquet"}:
            yield "raw/" + f.name, f
    reg = Path("data/outputs/pilot-03")
    for f in sorted(reg.iterdir()):
        if f.name.startswith("withdrawn-") or f.name in [
            "ca",
            "ingredients",
            "status",
            "mhra",
            "medicines.xlsx",
            "drugs",
        ]:
            yield "regulatory/" + f.name, f


if __name__ == "__main__":
    manifest = {}
    for name, file in required(Path(sys.argv[1])):
        with file.open("rb") as stream:
            manifest[name] = hashlib.file_digest(stream, "sha256").hexdigest()
        if file.suffix in {".zip", ".xlsx"} or file.name == "drugs":
            with ZipFile(file) as z:
                if z.testzip() is not None:
                    raise ValueError(name)
        print(name, flush=True)
    Path("data/extended/inputs.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n"
    )
