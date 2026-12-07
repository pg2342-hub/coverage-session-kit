"""Download each deal's press release and the buyer's XBRL facts from SEC EDGAR.

Needs SEC_USER_AGENT (SEC asks automated clients to identify themselves). Writes data/sources/<id>.json.
Run in GitHub Actions: .github/workflows/fetch-data.yml.
"""

from __future__ import annotations

import json
import os
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from kit.sources import build_facts, html_to_text  # noqa: E402

UA = os.environ["SEC_USER_AGENT"]
ROOT = Path(__file__).resolve().parents[1]


def get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "identity"})
    with urllib.request.urlopen(req, timeout=60) as r:
        body = r.read()
    time.sleep(0.25)  # stay well under SEC's 10 requests a second
    return body


def main() -> None:
    deals = json.loads((ROOT / "data/deals.json").read_text())
    out_dir = ROOT / "data/sources"
    out_dir.mkdir(parents=True, exist_ok=True)
    for d in deals:
        folder = d["adsh"].replace("-", "")
        url = f"https://www.sec.gov/Archives/edgar/data/{d['cik']}/{folder}/{d['file']}"
        release = html_to_text(get(url).decode("utf-8", errors="replace"))
        cf = json.loads(get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{d['cik']:010d}.json"))
        facts = build_facts(cf, before=d["announced"])
        rec = {"id": d["id"], "release_url": url, "release_text": release, "facts": facts}
        (out_dir / f"{d['id']}.json").write_text(json.dumps(rec, indent=1, ensure_ascii=False) + "\n")
        print(f"{d['id']}: release {len(release):,} chars, facts {sorted(facts)}")


if __name__ == "__main__":
    main()
