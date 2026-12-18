"""Measure dated source differences separately from graph coverage and actions."""

import csv, json, re, subprocess, hashlib, sys, io, zipfile
from collections import defaultdict, Counter
from pathlib import Path
import pyarrow.parquet as pq
from fyp_drift.graph import graph_index
from fyp_drift.source import pg_restore, valid_id

OUT = Path("data/extended")
DUMPS = [
    "08262018",
    "05162020",
    "20200918",
    "010_05_2021",
    "07_22_2022",
    "08222022",
    "05102023",
    "11012023",
    "09022026",
    "2026-09-25",
]


def relationships(file):
    result = defaultdict(set)
    with open(file) as data:
        for row in csv.DictReader(data, delimiter="\t", quoting=csv.QUOTE_NONE):
            pair = (row["struct_id"], row["snomed_conceptid"])
            if all(map(valid_id, pair)):
                result[row["relationship_name"]].add(pair)
    if not result["indication"]:
        raise ValueError(file)
    return result


def mondo(file):
    codes = defaultdict(set)
    terms = {}
    for block in file.read_text().split("\n[Term]\n")[1:]:
        block = block.split("\n[")[0]
        ident = block.splitlines()[0].removeprefix("id: ")
        terms[ident] = (
            "is_obsolete: true" in block,
            re.findall("^replaced_by: (\\S+)", block, re.M),
        )
        if not terms[ident][0]:
            for code in re.findall("^xref: SCTID:(\\d+)", block, re.M):
                codes[code].add(ident)
    return codes, terms


def structures():
    names = {}
    with subprocess.Popen(
        [
            pg_restore(),
            "-a",
            "-t",
            "structures",
            "-f",
            "-",
            str(next(Path("data/raw").glob("*.pgdump"))),
        ],
        stdout=subprocess.PIPE,
    ) as p:
        for line in p.stdout:
            if line.startswith(b"COPY public.structures "):
                cols = line.split(b"(")[1].split(b")")[0].split(b", ")
                for row in p.stdout:
                    if row.strip() == rb"\.":
                        break
                    fields = row.split(b"\t")
                    names[fields[cols.index(b"id")].decode()] = (
                        fields[cols.index(b"name")].decode().lower()
                    )
        if p.wait() or not names:
            raise ValueError("structures")
    return names


def approval_dates():
    dates = defaultdict(list)
    with zipfile.ZipFile("data/outputs/pilot-03/drugs") as z:

        def rows(name):
            return csv.DictReader(
                io.TextIOWrapper(z.open(name + ".txt"), encoding="latin1"),
                delimiter="\t",
                quoting=csv.QUOTE_NONE,
            )

        apps = defaultdict(set)
        for r in rows("Products"):
            apps[r["ApplNo"]].add(r["ActiveIngredient"].lower())
        for r in rows("Submissions"):
            if r["SubmissionStatus"] == "AP" and r["SubmissionType"] == "ORIG":
                for name in apps[r["ApplNo"]]:
                    dates[name].append(r["SubmissionStatusDate"][:10])
    return {k: min(v) for k, v in dates.items()}


def action(observed, available, mapped, guarded):
    if guarded and (not available or not mapped):
        return "defer"
    return "retain" if observed else "retire"


def run(base):
    metrics = {}
    mapping = list(csv.DictReader(open("data/outputs/pilot-01/mapping.csv")))
    graph = {
        (r["struct_id"], r["snomed_conceptid"])
        for r in mapping
        if r["graph_status"] != "no_exact_match"
    }
    metrics["01"] = dict(
        Counter(r["release_status"] + "_" + r["graph_status"] for r in mapping)
    )
    full_index, graph_counts = graph_index(
        pq.read_table("data/raw/drug_disease.parquet").to_pylist(),
        pq.read_table("data/raw/disease.parquet").to_pylist(),
    )
    metrics["01"]["dc_edges"] = graph_counts["drugcentral_indication_edges"]
    history = []
    seen = set()
    prev = None
    fingerprints = {}
    with open(OUT / "deltas.csv", "w") as stream:
        w = csv.writer(stream)
        w.writerow(["export", "change", "structure", "snomed", "in_graph_mapping"])
        for token in DUMPS:
            (f,) = OUT.glob("*" + token + "*.tsv")
            digest = hashlib.sha256(f.read_bytes()).hexdigest()
            current = relationships(f)
            ind = current["indication"]
            stats = {
                "file": f.name[:-4],
                "pairs": len(ind),
                "identical_table_to": fingerprints.get(digest),
            }
            fingerprints.setdefault(digest, stats["file"])
            if prev is not None:
                lost = prev - ind
                new = ind - prev
                stats.update(
                    lost=len(lost),
                    gained=len(new),
                    returned=len(new & seen),
                    lost_in_graph=len(lost & full_index.keys()),
                    switched_to_contra=len(lost & current["contraindication"]),
                    new_contra_on_retained=len(
                        (ind & prev) & (current["contraindication"] - previous_contra)
                    ),
                )
                for kind, pairs in [("lost", lost), ("new", new)]:
                    for pair in sorted(pairs):
                        w.writerow([token, kind, *pair, pair in full_index])
            history.append(stats)
            if token == "11012023":
                old = ind
            prev = ind
            previous_contra = current["contraindication"]
            seen.update(ind)
    metrics["08"] = history
    # Associations persisting under other SNOMED codes are potential remaps.
    losses = []
    for i, token in enumerate(DUMPS):
        (f,) = OUT.glob("*" + token + "*.tsv")
        with f.open() as stream:
            rec = [
                r
                for r in csv.DictReader(stream, delimiter="\t", quoting=csv.QUOTE_NONE)
                if r["relationship_name"] == "indication"
                and valid_id(r["snomed_conceptid"])
            ]
        assoc = {(r["struct_id"], r["snomed_conceptid"]): r for r in rec}
        if i:
            for key in sorted(prior.keys() - assoc.keys()):
                for k in sorted(assoc.keys() - prior.keys()):
                    if k[0] == key[0]:
                        losses.append(
                            [
                                token,
                                *key,
                                k[1],
                                prior[key]["concept_name"],
                                assoc[k]["concept_name"],
                                prior[key]["id"] == assoc[k]["id"],
                            ]
                        )
        prior = assoc
    with open(OUT / "loss_review.csv", "w") as stream:
        w = csv.writer(stream)
        w.writerow(
            [
                "export",
                "structure",
                "lost",
                "new",
                "old_name",
                "new_name",
                "same_association",
            ]
        )
        w.writerows(losses)
    metrics["08_loss_review"] = {
        "same_drug_additions": len(set(tuple(r[:3]) for r in losses)),
        "same_row_id": len(set(tuple(r[:3]) for r in losses if r[-1])),
    }
    if (
        ind - old
        != {
            (r["struct_id"], r["snomed_conceptid"])
            for r in mapping
            if r["release_status"] == "new_only"
        }
        or not graph <= ind & old
    ):
        raise ValueError("Pilot 01 does not agree")
    names = structures()
    dates = approval_dates()
    stats = Counter()
    with open(OUT / "additions.csv", "w") as file:
        w = csv.writer(file)
        w.writerow(
            [
                "structure",
                "snomed",
                "name",
                "first_exact_FDA_product_approval",
                "prior_indication_drug",
                "prior_condition",
            ]
        )
        drugs = {k for k, v in old}
        conditions = {v for k, v in old}
        for k, v in sorted(ind - old):
            dt = dates.get(names[k], "")
            stats[
                "previous_drug_"
                + str(k in drugs)
                + "_previous_condition_"
                + str(v in conditions)
            ] += 1
            stats[
                "first_product_approval_"
                + (
                    "unknown"
                    if not dt
                    else (
                        "prior"
                        if dt <= "2023-11-01"
                        else "window" if dt <= "2026-09-25" else "later"
                    )
                )
            ] += 1
            w.writerow([k, v, names[k], dt, k in drugs, v in conditions])
    metrics["05"] = dict(stats, distinct_structures=len({k for k, v in ind - old}))
    a, b = [
        mondo(base / "MONDO" / ("mondo-" + date + ".obo"))
        for date in ("2023-09-12", "2026-09-01")
    ]
    affected = set()
    codes = {v for k, v in graph}
    diff = Counter()
    with open(OUT / "ontology.csv", "w") as f:
        w = csv.writer(f)
        w.writerow(["snomed", "prior", "later", "class"])
        for code in sorted(codes):
            x, y = a[0][code], b[0][code]
            label = (
                ("unchanged" if x else "unmapped")
                if x == y
                else "gained" if not x else "lost" if not y else "changed"
            )
            diff[label] += 1
            if x != y:
                affected.add(code)
            w.writerow([code, "|".join(sorted(x)), "|".join(sorted(y)), label])
    terms = {y for x in codes for y in a[0][x]}
    metrics["07"] = dict(
        diff,
        distinct_codes=len(codes),
        pairs_with_xref_difference=sum(v in affected for k, v in graph),
        newly_obsolete=sum(b[1].get(t, (False,))[0] for t in terms),
    )
    conflicts = Counter()
    with open(OUT / "conflicts.csv", "w") as f:
        w = csv.writer(f)
        w.writerow(["drug", "disease", "dc", "ot"])
        for p in pq.read_table("data/raw/drug_disease.parquet").to_pylist():
            rel = {
                r["source"]: r["relation"]
                for r in p["properties"]["relation_assertions"] or []
            }
            if (
                "DRUG_CENTRAL" in rel
                and "OPEN_TARGETS" in rel
                and len(set(rel.values())) > 1
            ):
                conflicts[rel["DRUG_CENTRAL"]] += 1
                w.writerow(
                    [p["from"], p["to"], rel["DRUG_CENTRAL"], rel["OPEN_TARGETS"]]
                )
    metrics["09"] = dict(
        conflicts,
        concurrent_source_indication_contra=len(ind & current["contraindication"]),
    )
    metrics["10"] = {}
    # Inject deterministic observation failures into source-retained controls only.
    controls = [
        r
        for r in mapping
        if r["graph_status"] == "one_exact_match" and r["release_status"] == "in_both"
    ]
    for condition in ["normal", "timeout", "unresolved_id", "silent_omission"]:
        metrics["10"][condition] = {}
        for guarded in [False, True]:
            actions = Counter(
                action(
                    condition == "normal",
                    condition != "timeout",
                    condition != "unresolved_id",
                    guarded,
                )
                for row in controls
            )
            metrics["10"][condition]["guarded" if guarded else "naive"] = actions
    return metrics


if __name__ == "__main__":
    result = run(Path(sys.argv[1]))
    (OUT / "source.json").write_text(json.dumps(result, indent=2))
    print(result)
