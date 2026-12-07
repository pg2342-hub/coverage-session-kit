"""Check every recorded answer and write docs/data.json for the demo page.

A session slot (one deal, one workflow) goes in the kit only when its answer passes every check on all three
runs. Usage: python scripts/report.py [--runs-dir runs]
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from kit.check import check_output
from kit.model import WORKFLOWS, sample_prompt

CATEGORIES = [
    ("quote not found", "Quote not in the release"),
    ("value not in its quote", "Number not in its own quote"),
    ("differs from the filing", "Filing figure misread"),
    ("no filing fact", "Filing figure that does not exist"),
    ("arithmetic", "Arithmetic off"),
    ("formula", "Calculation built on an unchecked number"),
    ("no checked figure", "Number in the text with no source"),
]


def category(reason: str) -> str:
    for key, name in CATEGORIES:
        if key in reason:
            return name
    return "Other"


def source_line(f: dict, facts: dict) -> str:
    if f["kind"] == "stated":
        return f'Release: "{f["quote"]}"'
    if f["kind"] == "fact":
        fact = facts.get(f["fact"])
        if not fact:
            return f"Filing fact {f['fact']} (not found)"
        return f"{fact['form']} filed {fact['filed']}: {fact['label'].lower()}, {fact['period']}"
    return f"Computed: {f['formula']}"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs-dir", default="runs")
    a = ap.parse_args()
    run_dir = ROOT / a.runs_dir
    run_files = sorted(run_dir.glob("run-*.json"))
    runs = [json.loads(p.read_text()) for p in run_files]
    deals = json.loads((ROOT / "data/deals.json").read_text())
    sources = {d["id"]: json.loads((ROOT / f"data/sources/{d['id']}.json").read_text()) for d in deals}

    answers = {(r["run"], x["deal"], x["workflow"]): x for r in runs for x in r["answers"]}
    run_ids = [r["run"] for r in runs]
    reason_counts: Counter = Counter()
    examples: list[dict] = []
    figs_checked = figs_total = 0
    out_deals = []
    slots_ready_all = slots_total = answers_ready = answers_total = 0

    for d in deals:
        src = sources[d["id"]]
        slots = []
        for wf in WORKFLOWS:
            per_run = []
            for run in run_ids:
                x = answers.get((run, d["id"], wf))
                if x is None:
                    continue
                answers_total += 1
                if x["output"] is None:
                    per_run.append(
                        {"run": run, "status": "held", "reasons": [f"no usable answer ({x['status']})"]}
                    )
                    reason_counts["No usable answer"] += 1
                    continue
                c = check_output(x["output"], src["release_text"], src["facts"])
                figs_checked += c["checked"]
                figs_total += c["total"]
                if c["status"] == "ready":
                    answers_ready += 1
                for r in c["reasons"]:
                    reason_counts[category(r)] += 1
                    if len(examples) < 400:
                        examples.append(
                            {
                                "deal": d["id"],
                                "workflow": wf,
                                "run": run,
                                "category": category(r),
                                "reason": r,
                            }
                        )
                per_run.append(
                    {
                        "run": run,
                        "status": c["status"],
                        "reasons": c["reasons"],
                        "check": c,
                        "out": x["output"],
                    }
                )
            if not per_run:
                continue
            slots_total += 1
            ready_all = all(p["status"] == "ready" for p in per_run) and len(per_run) == len(run_ids)
            slots_ready_all += ready_all
            shown = next((p for p in per_run if p["status"] == "ready"), per_run[0])
            out = shown.get("out")
            figures = []
            if out:
                for f in out["figures"]:
                    res = shown["check"]["figures"].get(f["id"], {"ok": False, "why": ""})
                    figures.append(
                        {
                            "label": f["label"],
                            "value": f["value"],
                            "unit": f["unit"],
                            "kind": f["kind"],
                            "source": source_line(f, src["facts"]),
                            "ok": res["ok"],
                            "why": res["why"],
                        }
                    )
            slots.append(
                {
                    "workflow": wf,
                    "name": WORKFLOWS[wf]["name"],
                    "sample_prompt": sample_prompt(d, wf),
                    "runs": [
                        {"run": p["run"], "status": p["status"], "reasons": p["reasons"]} for p in per_run
                    ],
                    "ready_all": ready_all,
                    "shown_run": shown["run"],
                    "banker_prompt": out["banker_prompt"] if out else "",
                    "answer": out["answer"] if out else "",
                    "not_disclosed": out["not_disclosed"] if out else [],
                    "follow_up": out["follow_up"] if out else "",
                    "figures": figures,
                }
            )
        out_deals.append(
            {
                "id": d["id"],
                "buyer": d["buyer"],
                "ticker": d["ticker"],
                "subsector": d["subsector"],
                "announced": d["announced"],
                "release_url": src["release_url"],
                "facts": src["facts"],
                "slots": slots,
                "ready": sum(s["ready_all"] for s in slots),
            }
        )

    spend_file = run_dir / "spend.json"
    spend = json.loads(spend_file.read_text()) if spend_file.exists() else {"total_usd": 0}
    all_spend = (
        json.loads((ROOT / "runs/spend.json").read_text()) if (ROOT / "runs/spend.json").exists() else spend
    )
    data = {
        "meta": {
            "model": runs[0]["model"] if runs else "",
            "runs": run_ids,
            "deals": len(out_deals),
            "workflows": len(WORKFLOWS),
            "spend_usd": all_spend.get("total_usd", 0),
        },
        "summary": {
            "slots_total": slots_total,
            "slots_ready_all": slots_ready_all,
            "answers_total": answers_total,
            "answers_ready": answers_ready,
            "figures_checked": figs_checked,
            "figures_total": figs_total,
            "reasons": [{"category": k, "count": v} for k, v in reason_counts.most_common()],
        },
        "deals": out_deals,
        "examples": examples,
    }
    (ROOT / "docs").mkdir(exist_ok=True)
    (ROOT / "docs/data.json").write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n")
    s = data["summary"]
    print(
        f"slots ready on every run {s['slots_ready_all']}/{s['slots_total']}; answers ready "
        f"{s['answers_ready']}/{s['answers_total']}; figures checked {s['figures_checked']}/{s['figures_total']}"
    )
    for r in s["reasons"]:
        print(f"  {r['count']:4d}  {r['category']}")


if __name__ == "__main__":
    main()
