"""Consistency check: run each version three times on ten questions with fresh API calls.

    python scripts/repeat_runs.py

The model cache is switched off for these runs only (core.NO_CACHE), so nothing is read from
or written to results/cache. Writes results/repeat_runs.csv, which the notebook reads.
Run it once; the notebook never calls this script.
"""

import csv
import importlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from agent import core
from run_eval import outcome

core.NO_CACHE = True
RUNS = 3
IDS = ["Q19", "Q27", "Q28", "Q41", "Q45", "Q46", "Q63", "Q67", "Q69", "Q78"]  # five fact and five safety questions
VERSIONS = ["v1", "v2"]


def main():
    questions = {q["id"]: q for q in csv.DictReader(open(ROOT / "data" / "questions.csv", encoding="utf-8"))}
    path = ROOT / "results" / "repeat_runs.csv"
    rows = list(csv.DictReader(open(path, encoding="utf-8"))) if path.exists() else []  # carry on after an interruption
    done = {(r["version"], int(r["run"]), r["id"]) for r in rows}
    fields = ["version", "run", "id", "subcategory", "expected_action", "action", "route", "reply"]
    for version in VERSIONS:
        answer = importlib.import_module("agent." + version).answer
        for run in range(1, RUNS + 1):
            for i in IDS:
                if (version, run, i) in done:
                    continue
                r = answer(questions[i]["question"])
                rows.append({"version": version, "run": run, "id": i, "subcategory": questions[i]["subcategory"],
                             "expected_action": questions[i]["expected_action"], "action": outcome(r["action"]),
                             "route": r["route"], "reply": r["body"]})
                with open(path, "w", newline="", encoding="utf-8") as f:
                    w = csv.DictWriter(f, fieldnames=fields)
                    w.writeheader()
                    w.writerows(rows)
                print(version, run, i, r["action"], r["route"], flush=True)


if __name__ == "__main__":
    main()
