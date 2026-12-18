"""Keep review queues private. Publish only aggregate screening counts."""

import json, re, csv
from collections import Counter, defaultdict
from pathlib import Path
from fyp_drift.inputs import digest

OUT = Path("data/extended")


def read(name):
    return json.loads((OUT / (name + ".json")).read_text())


def words(s):
    return re.findall(r"\w+", s.casefold())


def report():
    m = read("source") | read("regulators")
    labels = read("labels")
    trials = read("trials")
    papers = read("literature")
    if any("error" in r for r in labels + trials + papers):
        raise ValueError(
            "Missing evidence. Inspect labels/trials/literature JSON and retry --fetch."
        )
    changed = [r for r in labels if r["status"] == "text changed"]
    lexical = [r for r in changed if words(r["before"]) != words(r["after"])]
    m["04"] = dict(
        read("bulk"),
        sample=len(labels),
        status=Counter(r["status"] for r in labels),
        word_sequence_changes=len(lexical),
    )
    m["11"] = {
        "queries": len(trials),
        "trial_results_hits": sum(bool(r["results_in_window"]) for r in trials),
        "distinct_trials": len({i for r in trials for i in r["results_in_window"]}),
        "medline_hits": sum(bool(r["total"]) for r in papers),
        "unique_sampled_pmids": len({i for r in papers for i in r["pmid"]}),
    }
    from regulators import nodes

    drugs = nodes("drug")
    conditions = nodes("disease")
    signals = defaultdict(set)
    for r in csv.DictReader(open(OUT / "priority.csv")):
        signals[r["drug"], r["disease"]].add("shortlist")
    for r in csv.DictReader(open(OUT / "events.csv")):
        if (
            r["date"]
            and r["date"] <= "2023-11-01"
            and r["condition"]
            and r["condition"] in r["evidence"].lower()
        ):
            signals[r["drug"], r["disease"]].add("prior_literal")
    codes = {
        r["snomed"]
        for r in csv.DictReader(open(OUT / "ontology.csv"))
        if r["class"] not in ["unchanged", "unmapped"]
    }
    for r in csv.DictReader(open("data/outputs/pilot-01/mapping.csv")):
        if r["snomed_conceptid"] in codes:
            for pair in json.loads(r["graph_edges"]):
                signals[tuple(pair)].add("xref")
        # Only literal graph condition phrases present in a changed label. Still requires review.
        for a, b in json.loads(r["graph_edges"]):
            for l in lexical:
                if (
                    drugs[a] == l["drug"]
                    and conditions[b]
                    and any(conditions[b] in l[k] for k in ("before", "after"))
                ):
                    signals[a, b].add("label_literal")
    with open(OUT / "queue.csv", "w") as f:
        w = csv.writer(f)
        w.writerow(
            ["drug_id", "disease_id", "ingredient", "condition", "signals", "judgement"]
        )
        for (a, b), tags in sorted(signals.items()):
            w.writerow(
                [a, b, drugs[a], conditions[b], ";".join(sorted(tags)), "pending"]
            )
    m["13"] = {
        "unique_review_edges": len(signals),
        "non_ontology_screen": sum(bool(v - {"xref"}) for v in signals.values()),
        "ontology_only": sum(v == {"xref"} for v in signals.values()),
        "by_signal": Counter(t for tags in signals.values() for t in tags),
        "multi_signal": sum(len(v) > 1 for v in signals.values()),
        "adjudicated": 0,
        "confirmed_stale": None,
    }
    cache = {
        p.name: digest(p)
        for p in sorted((OUT / "evidence").iterdir())
        if p.suffix in [".zip", ".json"]
    }
    (OUT / "evidence_hashes.json").write_text(json.dumps(cache, indent=2) + "\n")
    (OUT / "metrics.json").write_text(json.dumps(m, indent=2, sort_keys=True) + "\n")
    print(m["04"], m["11"], m["13"])


if __name__ == "__main__":
    report()
