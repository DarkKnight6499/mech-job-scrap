#!/usr/bin/env python3
"""Rank employers that already sponsor H-1B for mechanical-type engineering roles, from DOL LCA data.

Reads the gzipped LCA extracts (columns: CASE_STATUS, VISA_CLASS, SOC_CODE, SOC_TITLE, JOB_TITLE, EMPLOYER_NAME,
NAICS_CODE, WORKSITE_STATE, H_1B_DEPENDENT, ...), for example the ones on job-scrap's raw-lca branch
(https://github.com/DarkKnight6499/job-scrap/tree/raw-lca/lca_raw). Keeps Certified H-1B cases whose SOC code is a
mechanical, aerospace, manufacturing/industrial, materials, robotics/mechatronics, energy or chemical/process
engineering role, groups them by employer, and marks which employers the scraper already polls.

    python lca_mech.py build --files lca_raw/*.csv.gz         writes data/lca_mech_candidates.json
    python lca_mech.py names [--min 3] [--limit 400]          untracked employers, most filings first, one per line
                                                              (feed to: python discover_boards.py --from-file names.txt)
Staffing and IT-consulting NAICS (5613, 5614, 5415) are skipped: they file mechanical SOC codes for placements, not
for roles you could apply to directly. Case numbers are de-duplicated across files.
"""
import argparse
import collections
import csv
import gzip
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
CONFIG = HERE / "data" / "config.json"
OUT = HERE / "data" / "lca_mech_candidates.json"
SOC_PREFIX = ("17-2141", "17-2144", "17-2011", "17-2131", "17-2199", "17-2041", "17-2081", "17-3027", "17-2161")
SOC_TITLE_OK = re.compile(r"mechanical|aerospace|materials|robotics|mechatronic|energy|manufacturing|industrial|"
                          r"automotive|chemical|nuclear|marine|engineers, all other|mechanical engineering tech", re.I)
SOC_TITLE_NO = re.compile(r"photonic|validation|human factors", re.I)
SKIP_NAICS = ("5613", "5614", "5415")
SCHOOL = re.compile(r"universit|college|institute of technology|school", re.I)  # schools have no internship board here
GENERIC = set("""llc lp llp inc incorporated corp corporation co company ltd limited na n a plc the of and usa us
holdings group international technologies technology systems services solutions america americas north""".split())


def core(name):
    s = re.sub(r"[^a-z0-9& ]+", " ", str(name).lower().replace("&", " and "))
    words = [w for w in s.split() if w not in GENERIC]
    return " ".join(words) or s.strip()


def read_cases(files):
    seen = set()
    for p in files:
        with gzip.open(p, "rt", encoding="utf-8", errors="replace") as f:
            for r in csv.DictReader(f):
                cn = r["CASE_NUMBER"]
                if cn in seen:
                    continue
                seen.add(cn)
                if r["VISA_CLASS"] != "H-1B" or not r["CASE_STATUS"].startswith("Certified"):
                    continue
                soc, st = r["SOC_CODE"], r["SOC_TITLE"]
                if not soc.startswith(SOC_PREFIX) or not SOC_TITLE_OK.search(st) or SOC_TITLE_NO.search(st):
                    continue
                if r["NAICS_CODE"].startswith(SKIP_NAICS):
                    continue
                yield r


def tracked_cores():
    cfg = json.loads(CONFIG.read_text(encoding="utf-8"))
    return {core(c["name"]) for c in cfg["companies"]}


def build(a):
    groups = {}
    for r in read_cases(a.files):
        g = groups.setdefault(core(r["EMPLOYER_NAME"]), {"name": r["EMPLOYER_NAME"].title(), "lcas": 0,
                                                         "titles": collections.Counter(),
                                                         "states": collections.Counter(), "dependent": 0})
        g["lcas"] += 1
        g["titles"][r["SOC_TITLE"]] += 1
        g["states"][r["WORKSITE_STATE"]] += 1
        g["dependent"] += r.get("H_1B_DEPENDENT") == "Yes"  # absent in some extracts
    tracked = tracked_cores()
    out = []
    for k, g in sorted(groups.items(), key=lambda kv: -kv[1]["lcas"]):
        out.append({"name": g["name"], "core": k, "certified_lcas": g["lcas"], "tracked": k in tracked,
                    "h1b_dependent": g["dependent"] > g["lcas"] / 2,
                    "top_roles": [t for t, _ in g["titles"].most_common(3)],
                    "top_states": [s for s, _ in g["states"].most_common(3)]})
    OUT.write_text(json.dumps({"employers": out}, indent=1, ensure_ascii=False), encoding="utf-8")
    n_t = sum(e["tracked"] for e in out)
    print(f"{len(out)} employers with certified mechanical-type H-1B LCAs; {n_t} already polled, "
          f"{len(out) - n_t} not. wrote {OUT}")


def names(a):
    data = json.loads(OUT.read_text(encoding="utf-8"))["employers"]
    rows = [e for e in data if not e["tracked"] and e["certified_lcas"] >= a.min and not e["h1b_dependent"]
            and not SCHOOL.search(e["name"])]
    for e in rows[:a.limit]:
        print(e["name"])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--files", nargs="+", required=True)
    n = sub.add_parser("names")
    n.add_argument("--min", type=int, default=3)
    n.add_argument("--limit", type=int, default=400)
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    {"build": build, "names": names}[a.cmd](a)


if __name__ == "__main__":
    main()
