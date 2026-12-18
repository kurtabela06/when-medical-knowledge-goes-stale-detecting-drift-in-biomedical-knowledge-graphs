"""Conservative exact matching against DrugCentral-specific graph assertions."""

import csv
import json
from collections import Counter, defaultdict

import pyarrow as pa
import pyarrow.parquet as pq

from .inputs import DISEASES, DRUGS, EDGES
from .source import IDS, valid_id


def graph_snomed_id(code):
    """Recover a graph export's integral decimal ID when it can be represented exactly."""
    if valid_id(code):
        return code
    digits = code.removesuffix(".0")
    if digits != code and valid_id(digits) and int(digits) < 2**53:
        return digits
    return None


def check_schema(raw):
    """Check nested Arrow types in footers before loading any rows."""
    checks = {
        EDGES: ["from", "to", "properties.structure_id",
                "properties.relation_assertions[].source",
                "properties.relation_assertions[].relation"],
        DISEASES: ["id", "properties.snomed_concept_ids[]"],
        DRUGS: ["id", "properties.name", "properties.struct_id"],
    }
    for name, fields in checks.items():
        schema = pq.read_schema(raw / name)
        for field in fields:
            parent = schema
            try:
                for part in field.split("."):
                    parent = parent.field(part.removesuffix("[]")).type
                    if part.endswith("[]"):
                        if not (pa.types.is_list(parent) or pa.types.is_large_list(parent)):
                            raise TypeError
                        parent = parent.value_type
                if not (pa.types.is_string(parent) or pa.types.is_large_string(parent)):
                    raise TypeError
            except (KeyError, AttributeError, TypeError) as exc:
                raise ValueError(f"Mapping pending: check {name} field {field}") from exc
    return checks


def graph_index(edges, diseases):
    nodes = {}
    for row in diseases:
        node = row["id"]
        if not node or node in nodes:
            raise ValueError("Mapping pending: missing or duplicate disease node ID")
        nodes[node] = (row["properties"] or {}).get("snomed_concept_ids") or []
    matches = defaultdict(set)
    counts = Counter(edges=0, drugcentral_indication_edges=0, missing_comparable_ids=0,
                     missing_assertions=0, partial_disease_ids=0)
    for edge in edges:
        counts["edges"] += 1
        props = edge["properties"] or {}
        assertions = props.get("relation_assertions") or []
        if not assertions:
            counts["missing_assertions"] += 1
        if not any(a and (a.get("source") or "").casefold() in {"drugcentral", "drug_central"}
                   and (a.get("relation") or "").casefold() == "indication"
                   for a in assertions):
            continue
        counts["drugcentral_indication_edges"] += 1
        structure = props.get("structure_id")
        ends = (edge["from"], edge["to"])
        disease = [node for node in ends if node in nodes]
        if len(disease) != 1 or not all(ends) or not valid_id(structure):
            counts["missing_comparable_ids"] += 1
            continue
        codes = nodes[disease[0]]
        usable = [key for code in codes if code is not None and (key := graph_snomed_id(code))]
        if not usable:
            counts["missing_comparable_ids"] += 1
            continue
        if len(usable) < len(codes):
            counts["partial_disease_ids"] += 1
        for code in usable:
            matches[structure, code].add(ends)
    if not matches:
        raise ValueError(f"Mapping pending: no comparable keys. Check IDs and provenance. {dict(counts)}")
    return matches, counts


def map_pairs(raw, out):
    check_schema(raw)
    edges = pq.read_table(raw / EDGES, columns=["from", "to", "properties"])
    diseases = pq.read_table(raw / DISEASES, columns=["id", "properties"])
    matches, counts = graph_index(edges.to_pylist(), diseases.to_pylist())
    statuses = ("no_exact_match", "one_exact_match", "multiple_matches")
    summary = {k: Counter(dict.fromkeys(statuses, 0)) for k in ("old_only", "new_only", "in_both")}
    with ((out / "pairs.csv").open(encoding="utf-8", newline="") as src,
          (out / "mapping.csv").open("w", encoding="utf-8", newline="") as dst):
        reader = csv.DictReader(src)
        writer = csv.DictWriter(dst, fieldnames=[*reader.fieldnames, "graph_status", "graph_edges"])
        writer.writeheader()
        for row in reader:
            endpoints = sorted(matches.get(tuple(row[k] for k in IDS), ()))
            status = statuses[min(len(endpoints), 2)]
            summary[row["release_status"]][status] += 1
            writer.writerow({**row, "graph_status": status, "graph_edges": json.dumps(endpoints)})
    return {"graph": counts, "pairs_by_status": summary}
