"""Reconstruct the archived regulatory screen and count product-level controls."""

from pathlib import Path
import hashlib, csv, datetime, html, io, json, re, sys, zipfile
from collections import defaultdict, Counter
from xml.etree import ElementTree as ET
import pyarrow.parquet as pq

REG = Path("data/outputs/pilot-03")
OUT = Path("data/extended")


def rows():
    with zipfile.ZipFile(REG / "medicines.xlsx") as z:
        strings = [
            "".join(x.itertext()) for x in ET.fromstring(z.read("xl/sharedStrings.xml"))
        ]
        for row in ET.fromstring(z.read("xl/worksheets/sheet1.xml")).findall(
            ".//{*}row"
        ):
            a = [""] * 39
            for c in row:
                index = 0
                for letter in re.match("[A-Z]+", c.get("r")).group():
                    index = index * 26 + ord(letter) - 64
                if index > len(a):
                    continue
                value = c.findtext("{*}v", "")
                a[index - 1] = (
                    strings[int(value)]
                    if c.get("t") == "s"
                    else value or "".join(c.itertext())
                )
            if a[0] == "Human":
                yield a


def dt(s, fmt="%d/%m/%Y"):
    return datetime.datetime.strptime(s.split()[0], fmt).date().isoformat() if s else ""


def period(d):
    return (
        "unknown"
        if not d
        else (
            "prior" if d <= "2023-11-01" else "window" if d <= "2026-09-25" else "later"
        )
    )


def events():
    for file in sorted(REG.glob("withdrawn-*")):
        source = "oncology" if "cancer" in file.name else "other FDA"
        for tr in re.findall("<tr.*?>(.*?)</tr>", file.read_text(), re.S):
            cells = [
                " ".join(html.unescape(re.sub("<.*?>", "", i)).split())
                for i in re.findall("<td.*?>(.*?)</td>", tr, re.S)
            ]
            if cells:
                name = cells[0].split("(")[1].split(")")[0].split("; ")[-1].lower()
                yield source, dt(cells[-1], "%m/%d/%Y"), cells[0], re.sub(
                    r"-[a-z]{4}$", "", name
                ), cells[1], False
    eu = list(rows())
    live = {r[6].lower() for r in eu if r[3] == "Authorised"}
    for r in eu:
        if r[3] in {"Withdrawn", "Revoked", "Suspended"}:
            name = (r[6] or r[7]).lower()
            yield "EMA", dt(r[33] or r[34]), r[1], name, r[15], name in live


def nodes(name):
    return {
        x["id"]: (x["properties"]["name"] or "").lower()
        for x in pq.read_table(
            "data/raw/" + name + ".parquet", columns=["id", "properties"]
        ).to_pylist()
    }


def products(base, names):
    orange = defaultdict(set)
    with zipfile.ZipFile(next((base / "FDA/OrangeBook").glob("*.zip"))) as z:
        for row in csv.DictReader(
            io.TextIOWrapper(z.open("products.txt"), encoding="latin1"), delimiter="~"
        ):
            n = row["Ingredient"].lower()
            if n in names:
                orange[n].add(row["Type"])

    def purple(pattern):
        with next((base / "FDA/PurpleBook").glob(pattern)).open(
            encoding="utf-8-sig", errors="replace"
        ) as f:
            data = list(csv.reader(f))
        headings = [i for i, r in enumerate(data) if r[:1] == ["N/R/U"]]
        if len(headings) != 2:
            raise ValueError("Purple Book format")
        return {
            r[4].lower()
            for r in data[headings[-1] + 1 :]
            if len(r) > 4 and r[2].isdigit()
        } & names

    a, b = purple("*october*"), purple("*August*")
    return {
        "orange_names": len(orange),
        "orange_discontinued_and_active": sum(
            "DISCN" in x and bool(x & {"RX", "OTC"}) for x in orange.values()
        ),
        "purple_prior": len(a),
        "purple_later": len(b),
        "purple_added": len(b - a),
        "purple_missing": len(a - b),
    }


def run(base):
    drugs = nodes("drug")
    diseases = nodes("disease")
    edges = defaultdict(set)
    for r in csv.DictReader(open("data/outputs/pilot-01/mapping.csv")):
        if r["release_status"] == "in_both":
            for a, b in json.loads(r["graph_edges"]):
                edges[drugs[a]].add((a, b))
    matched = {}
    counts = defaultdict(Counter)
    priors = set()
    literal = set()
    with open(OUT / "events.csv", "w") as f:
        w = csv.writer(f)
        w.writerow(
            [
                "source",
                "date",
                "product",
                "ingredient",
                "evidence",
                "drug",
                "disease",
                "condition",
                "other_ema_product",
            ]
        )
        for source, date, product, name, text, alt in events():
            cohort = period(date)
            group = counts[source + " " + cohort]
            group["events"] += 1
            if name not in edges:
                continue
            group["ingredient_hits"] += 1
            for a, b in sorted(edges[name]):
                condition = diseases[b]
                w.writerow([source, date, product, name, text, a, b, condition, alt])
                if cohort == "prior":
                    priors.add((a, b))
                    if condition and condition in text.lower():
                        literal.add((a, b))
                key = ("EMA" if source == "EMA" else "FDA", date, a, b)
                if (
                    cohort == "window"
                    and not alt
                    and (name != "tazemetostat" or condition in text.lower())
                ):
                    matched[key] = (name, condition)
    # Replay the original manual decisions, never use these as ground truth.
    lookup = {hashlib.sha256("|".join(k).encode()).hexdigest(): k for k in matched}
    selected = [lookup[h] for h in json.loads(Path("pilot/shortlist.json").read_text())]
    with open(OUT / "priority.csv", "w") as f:
        w = csv.writer(f)
        w.writerow(["authority", "date", "drug", "disease", "ingredient", "condition"])
        for k in selected:
            w.writerow(k + matched[k])
    ca = {
        x["drug_code"]
        for x in json.load(open(REG / "ca"))
        if x["class_name"] == "Human" and x["number_of_ais"] == "1"
    }
    ing = {
        x["drug_code"]: x["ingredient_name"].split(" (")[0].lower()
        for x in json.load(open(REG / "ingredients"))
        if x["drug_code"] in ca
    }
    post = [
        ing[x["drug_code"]]
        for x in json.load(open(REG / "status"))
        if x["status"] == "Cancelled Post Market"
        and period(x["history_date"]) == "window"
        and ing.get(x["drug_code"]) in edges
    ]
    alerts = json.load(open(REG / "mhra"))["results"]
    return {
        "02": {k: v for k, v in counts.items() if k.startswith("oncology")},
        "03": {
            "screen": {k: v for k, v in counts.items() if not k.startswith("oncology")},
            "manual_recovered": len({tuple(k[2:]) for k in selected}),
            "manual_drugs": len({k[2] for k in selected}),
            "canada_product_hits": len(post),
            "canada_names": len(set(post)),
            "uk_title_flags": sum(
                bool(
                    re.search(
                        "licence suspension|withdrawal of marketing|revocation of marketing|suspension of marketing",
                        x["title"],
                        re.I,
                    )
                )
                for x in alerts
            ),
            "uk_alerts": len(alerts),
        },
        "06": {
            "ingredient_linked_edges": len(priors),
            "literal_condition_edges": len(literal),
        },
        "12": products(base, set(edges)),
    }


if __name__ == "__main__":
    result = run(Path(sys.argv[1]))
    (OUT / "regulators.json").write_text(json.dumps(result, indent=2))
    print(result)
