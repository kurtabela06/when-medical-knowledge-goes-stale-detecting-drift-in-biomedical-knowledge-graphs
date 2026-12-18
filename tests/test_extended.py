"""Small, offline checks for the extended pilot."""

import io
import zipfile

import pytest

from pilot.evidence import history, indication
from pilot.extract_history import collect
from pilot.longitudinal import action, mondo, relationships
from pilot.regulators import period
from pilot.report import words


def test_history_never_uses_future_or_earlier_version():
    rows = [{"published_date": "Nov 01, 2023", "spl_version": v} for v in (9, 10)] + [
        {"published_date": "Nov 02, 2023", "spl_version": 11}
    ]
    assert history(rows, "2023-11-01") == ("2023-11-01", 10)
    assert history(rows, "2023-10-31") is None


def test_section_and_identity():
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as z:
        z.writestr(
            "a.xml",
            """<document xmlns="urn:hl7-org:v3">
          <setId root="abc"/><versionNumber value="5"/>
          <section><code code="000"/><text>Unrelated</text></section>
          <section><code code="34067-9"/><text>Test <p>Indication</p></text></section>
        </document>""",
        )
    raw = archive.getvalue()
    assert indication(raw, "abc", 5) == "test indication"
    with pytest.raises(ValueError):
        indication(raw, "abc", 4)


def test_punctuation():
    assert words("A, B.") == words("a b")
    assert words("aged 17") != words("aged 7")


def test_copy_parser(tmp_path):
    dest = tmp_path / "extract"
    header = b"COPY public.omop_relationship (struct_id, snomed_conceptid, relationship_name) FROM stdin;\n"
    record = b"1\t2\tindication\n"
    collect(io.BytesIO(header + record * 2 + b"1\t0\tindication\n\\.\n"), dest)
    assert relationships(dest)["indication"] == {("1", "2")}
    with pytest.raises(ValueError):
        collect(io.BytesIO(header + record), dest)


def test_mondo_inactive_and_multiple(tmp_path):
    data = tmp_path / "a.obo"
    data.write_text(
        "format-version: 1.2\n[Term]\nid: MONDO:1\nxref: SCTID:123\n"
        "[Term]\nid: MONDO:2\nxref: SCTID:123\nis_obsolete: true\nreplaced_by: MONDO:1\n"
    )
    xrefs, terms = mondo(data)
    assert xrefs["123"] == {"MONDO:1"}
    assert terms["MONDO:2"] == (True, ["MONDO:1"])


@pytest.mark.parametrize(
    "date,expected",
    [
        ("", "unknown"),
        ("2023-11-01", "prior"),
        ("2023-11-02", "window"),
        ("2026-09-25", "window"),
        ("2026-09-26", "later"),
    ],
)
def test_period(date, expected):
    assert period(date) == expected


def test_unobservable_failure_is_a_miss():
    assert action(False, False, True, True) == "defer"
    assert action(False, True, False, True) == "defer"
    assert action(False, True, True, True) == "retire"
    assert action(False, False, True, False) == "retire"


def test_published_totals_reconcile():
    import json
    from pathlib import Path

    root = Path(__file__).resolve().parents[1] / "pilot"
    metrics = json.loads((root / "metrics.json").read_text())
    history = metrics["08"]
    for first, later in zip(history, history[1:]):
        assert first["pairs"] + later["gained"] - later["lost"] == later["pairs"]
    union = metrics["13"]
    assert (
        union["ontology_only"] + union["non_ontology_screen"]
        == union["unique_review_edges"]
    )
    assert sum(metrics["04"]["status"].values()) == metrics["04"]["sample"]
    assert (
        len(set(json.loads((root / "shortlist.json").read_text())))
        == metrics["03"]["manual_recovered"]
    )
    assert union["confirmed_stale"] is None
