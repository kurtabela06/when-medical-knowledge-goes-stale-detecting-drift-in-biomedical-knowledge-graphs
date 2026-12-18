"""Fingerprint local inputs without distributing data or storing workstation paths."""

import hashlib
import json
import shutil
from pathlib import Path
from tempfile import NamedTemporaryFile

OLD = "drugcentral.dump.11012023.sql"
NEW = "Drugcentral_2026-09-25.pgdump"
EDGES, DISEASES, DRUGS = "drug_disease.parquet", "disease.parquet", "drug.parquet"
FILES = (OLD, NEW, EDGES, DISEASES, DRUGS)
# Published file metadata for DOI 10.7910/DVN/IYNGEV, version 3.2.
GRAPH = {
    EDGES: (14220904, 1329176, "07cc4af0f740f36dd6f288ab7637cf25"),
    DISEASES: (14220892, 2968496, "f7f3c7b26276367204ff11ebcffdd2b9"),
    DRUGS: (14220910, 32960859, "d1c0a5addd593eab20dd81fa754e8e01"),
}


def save_json(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile("w", dir=path.parent, delete=False, encoding="utf-8") as temp:
        json.dump(obj, temp, indent=2, sort_keys=True)
        temp.write("\n")
    Path(temp.name).replace(path)


def digest(path, algorithm="sha256"):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, algorithm).hexdigest()


def describe(path):
    name = path.name
    info = dict(filename=name, bytes=path.stat().st_size, sha256=digest(path))
    if name == OLD:
        info.update(release="2023-11-01", url="https://unmtid-shinyapps.net/download/" + OLD + ".gz")
    elif name == NEW:
        info.update(release="2026-09-25",
                    url="https://unmtid-dbs.net/download/DrugCentral/2027/db_dump/" + NEW)
    else:
        file_id, size, md5 = GRAPH[name]
        # MD5 is used only to compare against the catalogue's published checksum.
        if info["bytes"] == size and digest(path, "md5") == md5:
            info.update(release="Dataverse 3.2", file_id=file_id,
                        url=f"https://dataverse.harvard.edu/api/access/datafile/{file_id}")
        else:
            info.update(release="pending", file_id="pending", url="pending")
        info["graph_build"] = "pending"
    return info


def stage(source, root):
    raw = root / "raw"
    raw.mkdir(parents=True, exist_ok=True)
    manifest = {}
    for name in FILES:
        original, copy = source / name, raw / name
        expected = describe(original)
        if not copy.exists():
            with original.open("rb") as src, copy.open("xb") as dst:
                shutil.copyfileobj(src, dst, 2**20)
        if copy.is_symlink() or copy.samefile(original) or describe(copy) != expected:
            raise ValueError(f"{name}: staged copy differs or is not independent")
        manifest[name] = expected
    path = root / "manifest.json"
    if path.exists() and json.loads(path.read_text()) != manifest:
        raise ValueError("Existing manifest differs. Use a fresh data directory.")
    save_json(path, manifest)
    return manifest


def verify(root):
    manifest = json.loads((root / "manifest.json").read_text())
    actual = {name: describe(root / "raw" / name) for name in FILES}
    if actual != manifest:
        raise ValueError("Input manifest mismatch. Check origin, sizes and checksums.")
    return actual
