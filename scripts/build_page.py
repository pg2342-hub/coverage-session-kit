"""Build docs/index.html from docs/data.json and the template. --check fails if the page is out of date."""

from __future__ import annotations

import argparse
import html
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from demo_chrome import chrome

SHARED_CSS = ROOT / "docs/shared.css"
WF_NAMES = ["Deal snapshot", "Size against the buyer", "What they paid", "Client call angle"]


def grid_svg(data: dict) -> str:
    deals = data["deals"]
    label_w, col_w, row_h, sq, gap, top = 210, 120, 30, 16, 5, 44
    width = label_w + col_w * 4
    height = top + row_h * len(deals) + 8
    parts = [
        f'<svg class="grid-svg" viewBox="0 0 {width} {height}" width="100%" role="img" '
        f'aria-label="Readiness of each session question on each run">'
    ]
    for j, name in enumerate(WF_NAMES):
        x = label_w + j * col_w
        words = name.split(" ")
        mid = (len(words) + 1) // 2
        for k, line in enumerate([" ".join(words[:mid]), " ".join(words[mid:])]):
            parts.append(f'<text x="{x}" y="{16 + k * 15}">{html.escape(line)}</text>')
    for i, d in enumerate(deals):
        y = top + i * row_h
        parts.append(f'<text class="lab" x="0" y="{y + 12}">{html.escape(d["buyer"])}</text>')
        for j, s in enumerate(d["slots"]):
            for k, r in enumerate(s["runs"]):
                x = label_w + j * col_w + k * (sq + gap)
                if r["status"] == "ready":
                    parts.append(
                        f'<rect x="{x}" y="{y}" width="{sq}" height="{sq}" rx="3" fill="var(--green)"/>'
                    )
                else:
                    parts.append(
                        f'<rect x="{x + 0.75}" y="{y + 0.75}" width="{sq - 1.5}" height="{sq - 1.5}" rx="3" '
                        'fill="var(--paper)" stroke="var(--ink)" stroke-width="1.5"/>'
                    )
    parts.append("</svg>")
    return "".join(parts)


def bars(data: dict) -> str:
    reasons = data["summary"]["reasons"]
    if not reasons:
        return '<p class="note">Nothing was held back.</p>'
    top = max(r["count"] for r in reasons)
    rows = []
    for r in reasons:
        pct = round(100 * r["count"] / top, 1)
        rows.append(
            f'<div class="bar"><span>{html.escape(r["category"])}</span><span class="track">'
            f'<i style="width:{pct}%"></i></span><span class="n">{r["count"]}</span></div>'
        )
    return "".join(rows)


def build() -> str:
    data = json.loads((ROOT / "docs/data.json").read_text())
    notes = json.loads((ROOT / "docs/notes.json").read_text()) if (ROOT / "docs/notes.json").exists() else {}
    s, m = data["summary"], data["meta"]
    deals_full = sum(1 for d in data["deals"] if d["ready"] == len(d["slots"]))
    dates = sorted(d["announced"] for d in data["deals"])
    page_data = {"deals": data["deals"]}
    for d in page_data["deals"]:
        d.pop("facts", None)
    fills = {
        "__SHARED_CSS__": SHARED_CSS.read_text().rstrip(),
        "__DESCRIPTION__": notes.get("description", ""),
        "__N_DEALS__": str(m["deals"]),
        "__N_WF__": str(m["workflows"]),
        "__N_RUNS__": str(len(m["runs"])),
        "__SLOTS_READY__": str(s["slots_ready_all"]),
        "__SLOTS_TOTAL__": str(s["slots_total"]),
        "__FIGS_OK__": f"{s['figures_checked']:,}",
        "__FIGS_TOTAL__": f"{s['figures_total']:,}",
        "__HELD_ANSWERS__": str(s["answers_total"] - s["answers_ready"]),
        "__ANSWERS_TOTAL__": str(s["answers_total"]),
        "__DEALS_FULL__": str(deals_full),
        "__DEALS_GAP__": str(len(data["deals"]) - deals_full),
        "__FIRST_DATE__": dates[0],
        "__LAST_DATE__": dates[-1],
        "__SPEND__": f"{m['spend_usd']:.2f}",
        "__MODEL__": m["model"],
        "__GRID_SVG__": grid_svg(data),
        "__BARS__": bars(data),
        "__CAUGHT_NOTE__": f'<p class="note">{html.escape(notes["caught"])}</p>'
        if notes.get("caught")
        else "",
        "__DATA__": json.dumps(page_data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/"),
    }
    page = (ROOT / "docs/template.head.html").read_text() + (ROOT / "docs/template.body.html").read_text()
    for k, v in fills.items():
        page = page.replace(k, v)
    return chrome(page, "coverage-session-kit")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    page = build()
    out = ROOT / "docs/index.html"
    if a.check:
        if not out.exists() or out.read_text() != page:
            sys.exit("docs/index.html is out of date: run python scripts/build_page.py")
        print("docs/index.html is up to date")
        return
    out.write_text(page)
    print(f"wrote {out} ({len(page):,} bytes)")


if __name__ == "__main__":
    main()
