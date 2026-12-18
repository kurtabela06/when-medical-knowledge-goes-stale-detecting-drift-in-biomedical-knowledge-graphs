"""Small, invented keys and labels only. No network or database connection."""

import csv
import hashlib
import json
import shutil
import subprocess
import sys
from argparse import Namespace
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from fyp_drift.__main__ import run
from fyp_drift.graph import check_schema, graph_index
from fyp_drift.inputs import DISEASES, DRUGS, EDGES, GRAPH, NEW, OLD, stage, verify
from fyp_drift.source import archive_header, read_indications, valid_id

FIXTURES = Path(__file__).parent / "fixtures"


def edge(structure, target, source="DrugCentral", relation="INDICATION"):
    return {"from": "d" + structure, "to": target, "relation": "INDICATION",
            "properties": {"structure_id": structure,
                           "relation_assertions": [{"source": source, "relation": relation}]}}


@pytest.fixture
def inputs(tmp_path):
    folder = tmp_path / "synthetic"
    folder.mkdir()
    shutil.copyfile(FIXTURES / "old.sql", folder / OLD)
    shutil.copyfile(FIXTURES / "synthetic.pgdump", folder / NEW)
    edges = [edge("1", "a"), edge("1", "a"), edge("2", "b"), edge("2", "c"),
             edge("3", "e", source="Other"), edge("3", "e", relation="CONTRAINDICATION"),
             edge("4", "missing"), edge("5", "f")]
    diseases = [{"id": name, "properties": {"snomed_concept_ids": [code]}}
                for name, code in zip("abcef", ["100", "200", "200", "300", "500"])]
    drugs = [{"id": "d1", "properties": {"name": "Example", "struct_id": "1"}}]
    for name, rows in [(EDGES, edges), (DISEASES, diseases), (DRUGS, drugs)]:
        pq.write_table(pa.Table.from_pylist(rows), folder / name)
    return folder


def rows(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def test_cli_smoke(inputs, tmp_path):
    root = tmp_path / "local"

    def cli(*args, expected=0):
        proc = subprocess.run([sys.executable, "-m", "fyp_drift", "--data", root, *args],
                              capture_output=True, text=True)
        assert proc.returncode == expected, proc.stderr
        return proc.stderr if expected else json.loads(proc.stdout)

    cli("stage", inputs)
    assert cli("validate")["new_columns"][0] == "struct_id"
    result = cli("compare", "--run", "demo")
    assert result["old"] == dict(source_rows=8, indication_rows=7, unusable_ids=2,
                                 unique_pairs=4, duplicate_rows_by_pair=1)
    assert result["new"]["indication_rows"] == 2
    assert result["unique_pairs_by_status"] == {"old_only": 3, "new_only": 1, "in_both": 1}
    out = root / "outputs" / "demo"
    pairs = rows(out / "pairs.csv")
    assert pairs[0]["old_concept_names"] == "Alpha | Alpha alias"
    assert pairs[-1]["new_concept_names"] == "Delta"
    assert pairs[-2]["struct_id"] == "5"
    assert rows(out / "old_rows.csv")[-2]["struct_id"] == r"\N"
    assert "required" in cli("map", "--run", "demo", expected=2)
    assert "Mapping pending" in cli("map", "--run", "demo", "--verified-ids", "demo", expected=1)
    assert not (out / "mapping.csv").exists()
    assert "exists" in cli("compare", "--run", "demo", expected=1)


def test_pinned_mapping(inputs, tmp_path, monkeypatch):
    # Pin only these synthetic files for this isolated test.
    for index, name in enumerate(GRAPH):
        data = (inputs / name).read_bytes()
        monkeypatch.setitem(GRAPH, name, (index, len(data), hashlib.md5(data).hexdigest()))
    args = Namespace(data=tmp_path / "local", run="demo", verified_ids="invented IDs")
    stage(inputs, args.data)
    args.action = "compare"
    run(args)
    args.action = "map"
    mapped = run(args)
    assert mapped["graph"]["missing_comparable_ids"] == 1
    assert mapped["pairs_by_status"]["old_only"] == {
        "no_exact_match": 1, "one_exact_match": 1, "multiple_matches": 1}
    out = args.data / "outputs" / "demo"
    assert [row["graph_status"] for row in rows(out / "mapping.csv")] == [
        "one_exact_match", "multiple_matches", "no_exact_match", "one_exact_match", "no_exact_match"]
    (out / "pairs.csv").write_text("changed")
    with pytest.raises(ValueError, match="comparison changed"):
        run(args)


@pytest.mark.parametrize("body, error", [
    (b"", "header"),
    (b"COPY public.omop_relationship (struct_id) FROM stdin;\n", "columns"),
    ((FIXTURES / "old.sql").read_bytes().splitlines(keepends=True)[0] + b"bad\n", "field count"),
    ((FIXTURES / "old.sql").read_bytes().split(b"\\.")[0], "Unterminated"),
])
def test_bad_copy(tmp_path, body, error):
    path = tmp_path / "invalid.sql"
    path.write_bytes(body)
    with pytest.raises(ValueError, match=error):
        read_indications(path, tmp_path / "rows.csv")


@pytest.mark.parametrize("bad", [None, "", "0", "00", "12a", "３", "-4", " 5"])
def test_bad_ids(bad):
    assert not valid_id(bad)


def test_manifest_change(inputs, tmp_path):
    root = tmp_path / "local"
    stage(inputs, root)
    (root / "raw" / OLD).write_bytes(b"changed")
    with pytest.raises(ValueError, match="manifest mismatch"):
        verify(root)
    with pytest.raises(ValueError, match="staged copy"):
        stage(inputs, root)
    assert (inputs / OLD).read_bytes() == (FIXTURES / "old.sql").read_bytes()


def test_not_custom_archive():
    with pytest.raises(ValueError, match="custom archive"):
        archive_header(FIXTURES / "old.sql")


def test_wrong_nested_type(inputs):
    pq.write_table(pa.Table.from_pylist([{"id": "a", "properties": {"snomed_concept_ids": "100"}}]),
                   inputs / DISEASES)
    with pytest.raises(ValueError, match="snomed_concept_ids"):
        check_schema(inputs)


def test_no_comparable_keys():
    with pytest.raises(ValueError, match="Mapping pending"):
        graph_index([edge("1", "a")], [{"id": "a", "properties": {"snomed_concept_ids": ["X:100"]}}])


def test_dataverse_source_and_decimal_snomed_export():
    edges = [edge("1", "a", source="DRUG_CENTRAL")]
    diseases = [{"id": "a", "properties": {"snomed_concept_ids": [
        "100.0", "0101", "100.5", "9007199254740992.0",
    ]}}]
    matches, counts = graph_index(edges, diseases)
    assert set(matches) == {("1", "100"), ("1", "0101")}
    assert counts["partial_disease_ids"] == 1
