"""Small fixed discovery sample. Cache official responses locally for offline replay."""

import json, datetime, subprocess, sys, time, urllib.parse, zipfile, io, re, hashlib
from pathlib import Path
from xml.etree import ElementTree as ET
from concurrent.futures import ThreadPoolExecutor

OUT = Path("data/extended")
CACHE = OUT / "evidence"
DM = "https://dailymed.nlm.nih.gov/dailymed/"
START = "2023-11-01"
END = "2026-09-25"


def get(name, url, online):
    p = CACHE / name
    if not p.exists():
        if not online:
            raise FileNotFoundError(name)
        time.sleep(0.55)
        tmp = p.with_suffix(".partial")
        subprocess.run(
            ["curl", "-fsSL", "--max-time", "25", "--retry", "1", "-o", str(tmp), url],
            check=True,
        )
        tmp.replace(p)
    return p.read_bytes()


def history(rows, cutoff):
    return max(
        (
            (
                datetime.datetime.strptime(r["published_date"], "%b %d, %Y")
                .date()
                .isoformat(),
                int(r["spl_version"]),
            )
            for r in rows
            if datetime.datetime.strptime(r["published_date"], "%b %d, %Y")
            .date()
            .isoformat()
            <= cutoff
        ),
        default=None,
    )


def indication(raw, sid, version):
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        xml = ET.fromstring(
            z.read(next(x for x in z.namelist() if x.lower().endswith(".xml")))
        )
    if (
        xml.find("{*}setId").get("root").lower() != sid
        or int(xml.find("{*}versionNumber").get("value")) != version
    ):
        raise ValueError("label identity")
    texts = []
    for section in xml.findall(".//{*}section"):
        code = section.find("{*}code")
        if code is not None and code.get("code") == "34067-9":
            texts.extend(" ".join(t.itertext()) for t in section.findall(".//{*}text"))
    return " ".join(" ".join(texts).lower().split())


def label(job):
    sid, name, online = job
    r = {"set": sid, "drug": name}
    try:
        h = json.loads(
            get(sid + ".json", DM + "services/v2/spls/" + sid + "/history.json", online)
        )
        rows = h["data"]["history"]
        for page in range(2, int(h["metadata"]["total_pages"]) + 1):
            data = json.loads(
                get(
                    f"{sid}-page{page}.json",
                    DM
                    + f"services/v2/spls/{sid}/history.json?page={page}&pagesize=100",
                    online,
                )
            )
            rows.extend(data["data"]["history"])
        if len(rows) != int(h["metadata"]["total_elements"]):
            raise ValueError("history count")
        a, b = [history(rows, d) for d in (START, END)]
        r.update(old=a, new=b)
        if not a or not b:
            return dict(r, status="missing endpoint")
        if a == b:
            return dict(r, status="same version")
        for k, (_, v) in zip(("before", "after"), (a, b)):
            r[k] = indication(
                get(
                    f"{sid}-{v}.zip",
                    DM + f"getFile.cfm?type=zip&setid={sid}&version={v}",
                    online,
                ),
                sid,
                v,
            )
        if not r["before"] or not r["after"]:
            return dict(r, status="missing section")
        return dict(
            r, status="text changed" if r["before"] != r["after"] else "text identical"
        )
    except Exception as e:
        return dict(r, status="unavailable", error=type(e).__name__)


def trial(job):
    name, condition, online = job
    query = urllib.parse.urlencode(
        {
            "query.intr": name,
            "query.cond": condition,
            "filter.overallStatus": "COMPLETED",
            "pageSize": 10,
            "countTotal": "true",
        }
    )
    key = hashlib.sha256(query.encode()).hexdigest()
    r = dict(drug=name, condition=condition)
    try:
        data = json.loads(
            get(
                key + ".json",
                "https://clinicaltrials.gov/api/v2/studies?" + query,
                online,
            )
        )
        hits = []
        for study in data["studies"]:
            p = study["protocolSection"]
            dt = p["statusModule"].get("resultsFirstPostDateStruct", {}).get("date", "")
            if study.get("hasResults") and len(dt) == 10 and START < dt <= END:
                hits.append(p["identificationModule"]["nctId"])
        return dict(r, results_in_window=hits, total=data["totalCount"])
    except Exception as e:
        return dict(r, error=type(e).__name__)


def literature(job):
    name, condition, online = job
    query = urllib.parse.urlencode(
        {
            "query": f'SRC:MED AND TITLE_ABS:"{name}" AND TITLE_ABS:"{condition}" AND FIRST_PDATE:[2023-11-02 TO 2026-09-25]',
            "format": "json",
            "pageSize": 10,
        }
    )
    key = hashlib.sha256(query.encode()).hexdigest()
    try:
        data = json.loads(
            get(
                key + ".json",
                "https://www.ebi.ac.uk/europepmc/webservices/rest/search?" + query,
                online,
            )
        )
        return dict(
            drug=name,
            condition=condition,
            total=data["hitCount"],
            pmid=[r["id"] for r in data["resultList"]["result"]],
        )
    except Exception as e:
        return dict(drug=name, condition=condition, error=type(e).__name__)


if __name__ == "__main__":
    import csv

    online = "--fetch" in sys.argv
    CACHE.mkdir(exist_ok=True)
    sets = json.loads((OUT / "sets.json").read_text())
    selected = {}
    for sid, (name, v, title) in sorted(sets.items(), key=lambda x: (-x[1][1], x[0])):
        selected.setdefault(name, sid)
    jobs = [(s, n, online) for n, s in list(selected.items())[:40]]
    pairs = [
        (r["ingredient"], r["condition"], online)
        for r in csv.DictReader(open("data/extended/priority.csv"))
    ]
    with ThreadPoolExecutor(2) as pool:
        for key, fn, tasks in [
            ("trials", trial, pairs),
            ("literature", literature, pairs),
            ("labels", label, jobs),
        ]:
            result = list(pool.map(fn, tasks))
            (OUT / (key + ".json")).write_text(json.dumps(result, indent=2))
            print(key, len(result), flush=True)
