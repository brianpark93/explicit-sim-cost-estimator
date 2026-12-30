"""Build data.js for the cost estimator from the review dataset.

Inputs : ../06_analysis/make_figures.py            (model size, method, device and timed runs are defined as in the paper)
         ../06_analysis/derived/grind_points.csv   (records with a step count; grind_res_ns = core- or GPU-ns per entity and step)
         ../03_data/runtime_records_v1.csv         (all records, read through make_figures)
         paper.bib                                 (authors and DOIs)
Output : data.js  (window.COSTDATA = {...})
"""
import csv, json, math, re, statistics as st, sys, unicodedata
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
BIB = Path(r"E:/Dropbox/2_저널페이퍼/06_basic_research/02_CompMech_Cost_Map_Review/paper_writing/paper.bib")
sys.path.insert(0, str(ROOT / "06_analysis"))
import make_figures as mf                                     # noqa: E402
from make_appendix import CODE_SHORT                          # noqa: E402


# ---------------------------------------------------------------- names of the studies and DOIs
ACCENT = {"'": "\u0301", "`": "\u0300", "^": "\u0302", '"': "\u0308", "~": "\u0303", "=": "\u0304", ".": "\u0307",
          "c": "\u0327", "v": "\u030c", "H": "\u030b", "r": "\u030a", "u": "\u0306", "k": "\u0328"}


def plain(s):
    """LaTeX text without braces and with accented letters."""
    s = re.sub(r"\\([`'^\"~=.]|[cvHruk](?=[\s{]))\s*\{?\\?([A-Za-z])\}?", lambda m: unicodedata.normalize("NFC", m[2] + ACCENT[m[1]]), s)
    for a, b in ((r"\o", "ø"), (r"\O", "Ø"), (r"\ss", "ß"), (r"\ae", "æ"), (r"\aa", "å"), (r"\l", "ł")):
        s = s.replace(a, b)
    return re.sub(r"[{}]", "", s).strip()


def read_bib(path):
    """{key: {field: value}} of the reference list."""
    text, out = path.read_text(encoding="utf-8"), {}
    field = re.compile(r"\s*,?\s*([A-Za-z]+)\s*=\s*(\{|\w+)")
    for m in re.finditer(r"@\w+\s*\{\s*([^,\s]+)\s*,", text):
        i, f = m.end(), {}
        while (g := field.match(text, i)):
            i = g.end()
            if g[2] == "{":
                depth, start = 1, i
                while depth:
                    depth += {"{": 1, "}": -1}.get(text[i], 0); i += 1
                f[g[1].lower()] = text[start:i - 1]
            else:
                f[g[1].lower()] = g[2]
        out[m[1]] = f
    return out


bib = read_bib(BIB)


def label(key):
    """Kondo and Makino / Gayzik et al."""
    last = [plain(a.split(",")[0] if "," in a else a.split()[-1]) for a in re.split(r"\s+and\s+", bib[key]["author"])]
    return last[0] if len(last) == 1 else f"{last[0]} and {last[1]}" if len(last) == 2 else f"{last[0]} et al."


def explicit(r):
    return "implicit" not in r["method"].lower() or "explicit" in r["method"].lower()


# ---------------------------------------------------------------- grind-time distributions
per = defaultdict(lambda: defaultdict(list))
for x in csv.DictReader(open(ROOT / "06_analysis/derived/grind_points.csv", encoding="utf-8")):
    per[(x["fam"], x["kind"])][x["key"]].append(float(x["grind_res_ns"]))
grind = {}
for (fam, kind), studies in per.items():
    meds = {k: st.median(v) for k, v in studies.items()}
    logs = [math.log10(v) for v in meds.values()]
    grind[f"{fam}|{kind}"] = {"median_ns": 10 ** st.median(logs), "min_ns": min(meds.values()),
                              "max_ns": max(meds.values()), "n_studies": len(meds), "studies": sorted(meds)}

# leave-one-study-out check: predict each study's grind time with the median of the other studies (same method, device)
errs, used = [], set()
for (fam, kind), studies in per.items():
    meds = {k: st.median(v) for k, v in studies.items()}
    if len(meds) < 3:
        continue
    for k, v in meds.items():
        others = [math.log10(w) for kk, w in meds.items() if kk != k]
        errs.append(abs(math.log10(v) - st.median(others))); used.add(k)
errs.sort()
loo = {"n": len(errs), "n_studies": len(used), "median_factor": 10 ** st.median(errs), "p80_factor": 10 ** errs[int(0.8 * (len(errs) - 1))]}

# ---------------------------------------------------------------- memory per entity (measured or stated use only)
rows = mf.read_rows()
mem = defaultdict(list)
for r in rows:
    g, n = re.search(r"\d+\.?\d*", r["mem_used_GB"]), mf.size_num(r["size_value"])
    if explicit(r) and g and n and "max fit" not in r["size_unit"] and "root" not in r["mem_used_GB"]:
        mem[mf.family(r["method"])].append((float(g.group()) * 1e9 / n, r["cite_key"]))
memory = {f: {"median_B": st.median(b for b, _ in v), "min_B": min(b for b, _ in v), "max_B": max(b for b, _ in v),
              "studies": [f"{label(k)} ({y})" for y, k in sorted({(bib[k]["year"], k) for _, k in v})]} for f, v in mem.items()}


# ---------------------------------------------------------------- published runs listed on the page: the timed runs of the paper with a measured run time
def hardware(s):
    """Hardware text without the remarks of the data collection."""
    s = re.sub(r"\s*\(paper:[^)]*\)|\s*\(\"x16 processor\"\)| per VTune; exact model NR", "", s)
    s = re.sub(r"\bmodel (?:NR|not stated)\b[^,)]*", "model not stated", s)
    s = re.sub(r"\((?:CPU )?NR\)", "(processor not stated)", s)
    return "not stated" if re.match(r"(NR\b|$)", s.strip()) else s.replace("68 cores/node", "68 cores per node")


pool, first = [], {}
for r in rows:
    case, key = r["case"], r["cite_key"]
    if case.startswith("same"):                               # "same, 32 PEs": repeat what is the same
        base = first[key].rsplit(",", 1)[0]
        case = base + ", " + re.sub(r"^same\b(?: model)?[ ,]*", "", case).removeprefix(base.split()[-1] + ", ")
    else:
        first[key] = case
    fam, tier = mf.family(r["method"]), r["tier"].split(" ")[0]
    n, t = mf.size_num(r["size_value"]), mf.num(r["runtime_s"])
    if not (n and t) or tier not in mf.TIERS or fam == "other" or not explicit(r) or "NOT COMPLETED" in r["runtime_basis"] \
            or mf.NOT_TOTAL.search(r["runtime_basis"]) or mf.PARTIAL.search(" ".join((r["runtime_basis"], r["case"], r["n_steps"]))) \
            or re.search(r"extrapolat|estimated|projected", r["runtime_basis"], re.I):
        continue
    kind, u = mf.parse_units(r["parallel_units"], r["hardware"])
    gpu = kind == "GPU" if kind else bool(re.search(r"GPU", r["parallel_units"]))
    word = "GPU" if gpu else "thread" if re.fullmatch(r"\d+ threads?", r["parallel_units"].strip()) else "core"
    pool.append({"label": label(key), "year": bib[key]["year"], "case": re.sub(r"\s*\((?:SoftwareX companion|Sec\.|avg of|mean )[^)]*\)", "", case),
                 "code": CODE_SHORT.get(key, re.sub(r"\s*\(.*?(\)|$)", "", r["code"]).strip()), "fam": fam, "gpu": gpu,
                 "n": n, "unit": re.sub(r"\s*\(.*", "", r["size_unit"]).replace("+", " and "), "hw": hardware(r["hardware"]),
                 "units": f"{u} {word}{'s' if u > 1 else ''}" if u else "GPU" if gpu else "cores not stated",
                 "tier": tier, "hours": t / 3600, "doi": plain(bib[key].get("doi", ""))})
bad = [(p["label"], f, p[f]) for p in pool for f in ("case", "code", "unit", "hw", "units") if re.search(r"\bNR\b|verify|\bsame\b|paper:|ambiguous|\b[A-Z][a-z]{2}\d{2}[a-z]?\b", p[f])]
assert not bad, bad

every = list(csv.DictReader(open(mf.DATA, encoding="utf-8-sig")))   # with the implicit runs that the dataset keeps for comparison
out = {"grind": grind, "loo": loo, "memory": memory, "pool": pool,
       "n_records": len(every), "n_studies": len({r["cite_key"] for r in every}),
       "rates": {"core_h_usd": 0.035, "gpu_h_usd": 2.45, "source": "Cornell CAC academic rates (review, price basis v1)"}}
(HERE / "data.js").write_text("window.COSTDATA = " + json.dumps(out, indent=1, ensure_ascii=False) + ";\n", encoding="utf-8")
print("grind combos", {k: (round(v["median_ns"], 1), v["n_studies"]) for k, v in grind.items()})
print("LOO", loo)
print("memory B/entity", {k: (round(v["median_B"]), v["studies"]) for k, v in memory.items()})
print("runs listed", len(pool), "of", len({(p["label"], p["year"]) for p in pool}), "studies, without DOI:", sorted({f"{p['label']} ({p['year']})" for p in pool if not p["doi"]}))
