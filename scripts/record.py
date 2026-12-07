"""Record Claude's answers for every deal and workflow through the Message Batches API.

Usage: python scripts/record.py --runs 1,2,3 [--only ecg,cr] [--workflows snapshot] [--tag pilot] [--batch ID]
--batch collects a batch that already ran (no new requests, no new spend).
Writes runs/<tag>/run-<n>.json and appends the cost to runs/spend.json. Runs in GitHub Actions (live.yml).
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import anthropic

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from kit.model import MODEL, PRICE, WORKFLOWS, request_params  # noqa: E402
from kit.sources import source_pack  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", default="1")
    ap.add_argument("--only", default="")
    ap.add_argument("--workflows", default="")
    ap.add_argument("--tag", default="")
    ap.add_argument("--batch", default="")
    a = ap.parse_args()
    runs = [int(r) for r in a.runs.split(",")]
    deals = json.loads((ROOT / "data/deals.json").read_text())
    if a.only:
        deals = [d for d in deals if d["id"] in a.only.split(",")]
    wfs = a.workflows.split(",") if a.workflows else list(WORKFLOWS)

    requests = []
    for d in deals:
        src = json.loads((ROOT / f"data/sources/{d['id']}.json").read_text())
        pack = source_pack(d, src["release_text"], src["facts"])
        for run in runs:
            for wf in wfs:
                requests.append(
                    {"custom_id": f"r{run}__{d['id']}__{wf}", "params": request_params(d, pack, wf)}
                )

    client = anthropic.Anthropic()
    batch = (
        client.messages.batches.retrieve(a.batch)
        if a.batch
        else client.messages.batches.create(requests=requests)
    )
    print(f"{'collecting' if a.batch else 'created'} batch {batch.id}: {len(requests)} requests")
    while batch.processing_status != "ended":
        time.sleep(30)
        batch = client.messages.batches.retrieve(batch.id)
        print(f"{datetime.now(UTC):%H:%M:%S} {batch.processing_status} ok={batch.request_counts.succeeded}")

    by_run: dict[int, list] = {r: [] for r in runs}
    tokens = {"input": 0, "output": 0, "cache_read": 0, "cache_write": 0}
    for res in client.messages.batches.results(batch.id):
        r, deal_id, wf = res.custom_id[1:].split("__")
        rec = {"deal": deal_id, "workflow": wf, "status": res.result.type, "output": None}
        if res.result.type == "succeeded":
            msg = res.result.message
            u = msg.usage
            tokens["input"] += u.input_tokens
            tokens["output"] += u.output_tokens
            tokens["cache_read"] += u.cache_read_input_tokens or 0
            tokens["cache_write"] += u.cache_creation_input_tokens or 0
            rec["stop_reason"] = msg.stop_reason
            text = next((b.text for b in msg.content if b.type == "text"), "")
            try:
                rec["output"] = json.loads(text) if msg.stop_reason == "end_turn" else None
            except json.JSONDecodeError:
                rec["status"] = "unparsed"
            if rec["output"] is None and rec["status"] == "succeeded":
                rec["status"] = f"stopped:{msg.stop_reason}"
        by_run[int(r)].append(rec)

    out_dir = ROOT / "runs" / a.tag if a.tag else ROOT / "runs"
    out_dir.mkdir(parents=True, exist_ok=True)
    for run, recs in by_run.items():
        recs.sort(key=lambda x: (x["deal"], list(WORKFLOWS).index(x["workflow"])))
        f = {"model": MODEL, "batch": batch.id, "run": run, "recorded": datetime.now(UTC).isoformat()}
        f["answers"] = recs
        (out_dir / f"run-{run}.json").write_text(json.dumps(f, indent=1, ensure_ascii=False) + "\n")
        print(f"run {run}: {len(recs)} answers, {sum(1 for x in recs if x['output'] is None)} unusable")

    cost = math.fsum(tokens[k] * PRICE[k] for k in tokens)
    spend_file = ROOT / "runs/spend.json"
    spend = json.loads(spend_file.read_text()) if spend_file.exists() else {"entries": []}
    if not any(e["batch"] == batch.id for e in spend["entries"]):
        spend["entries"].append(
            {
                "batch": batch.id,
                "date": datetime.now(UTC).date().isoformat(),
                "tag": a.tag or None,
                "runs": runs,
                "requests": len(requests),
                "tokens": tokens,
                "usd": round(cost, 2),
            }
        )
    spend["total_usd"] = round(math.fsum(e["usd"] for e in spend["entries"]), 2)
    spend_file.write_text(json.dumps(spend, indent=1) + "\n")
    print(f"tokens {tokens} cost ${cost:.2f}")


if __name__ == "__main__":
    main()
