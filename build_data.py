"""Build data.js for the cost-estimator prototype from the review dataset.

Inputs : ../06_analysis/derived/grind_points.csv  (records with a step count; grind_res_ns = core- or GPU-ns per entity-step)
         ../03_data/runtime_records_v1.csv         (all records; similar-study lookup and memory per entity)
         paper.bib                                  (DOIs for links)
Output : data.js  (window.COSTDATA = {...})
"""
import csv, json, math, re, statistics as st
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
BIB = Path(r"E:/Dropbox/2_저널페이퍼/06_basic_research/02_CompMech_Cost_Map_Review/paper_writing/paper.bib")


def family(method):
    m = method.lower()
    if "implicit" in m and "explicit" not in m:
        return None
    for key, fam in [(r"peridynam", "Peridynamics"), (r"\bmpm\b|material point", "MPM"), (r"\bsph\b|smoothed particle", "SPH"),
                     (r"\bdem\b|discrete element", "DEM"), (r"euler|\bale\b", "Euler/ALE"),
                     (r"\bfem?\b|finite element", "Lagrangian FE")]:
        if re.search(key, m):
            return fam
    return None


def num(s):
    m = re.search(r"[-+]?\d[\d,]*\.?\d*(?:[eE][-+]?\d+)?", (s or "").replace(",", ""))
    return float(m.group()) if m else None


# ---------------------------------------------------------------- grind-time distributions
g = list(csv.DictReader(open(ROOT / "06_analysis/derived/grind_points.csv", encoding="utf-8")))
per = defaultdict(lambda: defaultdict(list))
for x in g:
    per[(x["fam"], x["kind"])][x["key"]].append(float(x["grind_res_ns"]))
grind = {}
for (fam, kind), studies in per.items():
    meds = {k: st.median(v) for k, v in studies.items()}
    logs = [math.log10(v) for v in meds.values()]
    grind[f"{fam}|{kind}"] = {"median_ns": 10 ** st.median(logs), "min_ns": min(meds.values()),
                              "max_ns": max(meds.values()), "n_studies": len(meds), "studies": sorted(meds)}

# leave-one-study-out check: predict each study's grind with the median of the other studies (same family, device)
errs = []
for (fam, kind), studies in per.items():
    meds = {k: st.median(v) for k, v in studies.items()}
    if len(meds) < 3:
        continue
    for k, v in meds.items():
        others = [math.log10(w) for kk, w in meds.items() if kk != k]
        errs.append(abs(math.log10(v) - st.median(others)))
errs.sort()
loo = {"n": len(errs), "median_factor": 10 ** st.median(errs), "p80_factor": 10 ** errs[int(0.8 * (len(errs) - 1))]}

# ---------------------------------------------------------------- memory per entity (measured or stated use only)
rows = list(csv.DictReader(open(ROOT / "03_data/runtime_records_v1.csv", encoding="utf-8")))
mem = defaultdict(list)
for r in rows:
    fam = family(r["method"])
    gb, n = num(r["mem_used_GB"]), num(r["size_value"])
    if fam and gb and n and "max fit" not in r["size_unit"] and "root" not in r["mem_used_GB"]:
        mem[fam].append((gb * 1e9 / n, r["cite_key"]))
memory = {f: {"median_B": st.median(b for b, _ in v), "min_B": min(b for b, _ in v), "max_B": max(b for b, _ in v),
              "studies": sorted({k for _, k in v})} for f, v in mem.items()}

# ---------------------------------------------------------------- DOIs
doi = {}
cur = None
for line in open(BIB, encoding="utf-8"):
    m = re.match(r"\s*@\w+\{([^,]+),", line)
    if m:
        cur = m.group(1).strip()
    d = re.search(r"\bdoi\s*=\s*\{([^}]+)\}", line, re.I)
    if cur and d and cur not in doi:
        doi[cur] = d.group(1).strip()
    if m:  # one-line entries
        d = re.search(r"\bdoi\s*=\s*\{([^}]+)\}", line, re.I)
        if d:
            doi[cur] = d.group(1).strip()

# ---------------------------------------------------------------- similar-study pool (timed complete runs)
BAD = re.compile(r"per (time )?step|per cycle|per frame|steps\)|NOT COMPLETED|normali|projected|extrapolat|estimate", re.I)
pool = []
for r in rows:
    fam = family(r["method"])
    n, t = num(r["size_value"]), num(r["runtime_s"])
    if not (fam and n and t) or BAD.search(r["runtime_basis"]) or r["tier"] not in ("T1", "T2", "T3", "T4"):
        continue
    pool.append({"key": r["cite_key"], "year": r["pub_year"], "case": r["case"][:110], "code": r["code"][:40],
                 "fam": fam, "gpu": bool(re.search(r"gpu|nvidia|tesla|rtx|gtx|a100|h100|v100|titan|radeon", r["hardware"] + r["parallel_units"], re.I)),
                 "n": n, "unit": r["size_unit"][:20], "hw": r["hardware"][:60], "units": r["parallel_units"][:30],
                 "tier": r["tier"], "hours": t / 3600, "doi": doi.get(r["cite_key"], "")})

out = {"grind": grind, "loo": loo, "memory": memory, "pool": pool,
       "n_records": len(rows), "n_studies": len({r["cite_key"] for r in rows}),
       "rates": {"core_h_usd": 0.035, "gpu_h_usd": 2.45, "source": "Cornell CAC academic rates (review, price basis v1)"}}
(HERE / "data.js").write_text("window.COSTDATA = " + json.dumps(out, indent=1) + ";\n", encoding="utf-8")
print("grind combos", {k: (round(v["median_ns"], 1), v["n_studies"]) for k, v in grind.items()})
print("LOO", loo)
print("memory B/entity", {k: (round(v["median_B"]), v["studies"]) for k, v in memory.items()})
print("pool", len(pool), "doi", sum(bool(p["doi"]) for p in pool))
