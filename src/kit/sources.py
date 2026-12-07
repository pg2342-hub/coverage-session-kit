"""Turn SEC EDGAR responses into the source pack each workflow reads.

Two sources per deal: the buyer's announcement press release (Exhibit 99.1 to its 8-K) and a handful of the
buyer's own XBRL facts from filings made before the announcement. Everything here is pure, so tests can feed
it saved responses.
"""

from __future__ import annotations

import html
import re
from datetime import date
from html.parser import HTMLParser

REVENUE_TAGS = [
    "RevenueFromContractWithCustomerExcludingAssessedTax",
    "Revenues",
    "SalesRevenueNet",
    "RevenueFromContractWithCustomerIncludingAssessedTax",
]

# key -> (label, candidate us-gaap tags, kind)
FACTS = {
    "revenue_fy": ("Revenue, latest fiscal year", REVENUE_TAGS, "duration"),
    "operating_income_fy": ("Operating income, latest fiscal year", ["OperatingIncomeLoss"], "duration"),
    "net_income_fy": ("Net income, latest fiscal year", ["NetIncomeLoss", "ProfitLoss"], "duration"),
    "cash_latest": (
        "Cash and cash equivalents, latest balance sheet",
        [
            "CashAndCashEquivalentsAtCarryingValue",
            "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents",
        ],
        "instant",
    ),
    "long_term_debt_latest": (
        "Long-term debt, latest balance sheet",
        ["LongTermDebt", "LongTermDebtNoncurrent", "LongTermDebtAndCapitalLeaseObligations"],
        "instant",
    ),
}


class _Text(HTMLParser):
    BLOCK = {"p", "div", "br", "tr", "li", "h1", "h2", "h3", "h4", "table", "td", "th"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.skip += 1
        if tag in self.BLOCK:
            self.parts.append("\n" if tag != "td" and tag != "th" else " ")

    def handle_endtag(self, tag):
        if tag in ("script", "style") and self.skip:
            self.skip -= 1
        if tag in self.BLOCK and tag not in ("td", "th"):
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


def html_to_text(raw: str) -> str:
    """Plain text of a filing exhibit: one paragraph per line, single spaces inside lines."""
    p = _Text()
    p.feed(raw)
    text = html.unescape("".join(p.parts)).replace("\xa0", " ")
    lines = [re.sub(r"[ \t\r\f\v]+", " ", line).strip() for line in text.split("\n")]
    out: list[str] = []
    for line in lines:
        if line:
            out.append(line)
    return "\n".join(out)


def _days(start: str, end: str) -> int:
    return (date.fromisoformat(end) - date.fromisoformat(start)).days


def pick_fact(companyfacts: dict, tags: list[str], kind: str, before: str) -> dict | None:
    """Latest usable value for the first tag that has one, from filings made on or before `before`.

    Durations must be a full fiscal year from a 10-K. Instants can come from a 10-K or 10-Q. When two tags both
    have data, the one with the later period wins, so a company that switched revenue tags gets its newest year.
    """
    gaap = companyfacts.get("facts", {}).get("us-gaap", {})
    best = None
    for tag in tags:
        units = gaap.get(tag, {}).get("units", {}).get("USD", [])
        for u in units:
            if u.get("filed", "9999") > before:
                continue
            form = u.get("form", "")
            if kind == "duration":
                if form not in ("10-K", "10-K/A") or "start" not in u:
                    continue
                if not 330 <= _days(u["start"], u["end"]) <= 400:
                    continue
            elif form not in ("10-K", "10-K/A", "10-Q", "10-Q/A"):
                continue
            cand = {
                "tag": tag,
                "value": u["val"],
                "start": u.get("start"),
                "end": u["end"],
                "form": form,
                "filed": u["filed"],
                "accn": u["accn"],
            }
            key = (cand["end"], cand["filed"])
            if best is None or key > (best["end"], best["filed"]):
                best = cand
    return best


def build_facts(companyfacts: dict, before: str) -> dict:
    out = {}
    for key, (label, tags, kind) in FACTS.items():
        f = pick_fact(companyfacts, tags, kind, before)
        if f is None:
            continue
        period = f"fiscal year {f['start']} to {f['end']}" if kind == "duration" else f"as of {f['end']}"
        out[key] = {
            "label": label,
            "period": period,
            "usd_m": round(f["value"] / 1e6, 1),
            "tag": f["tag"],
            "form": f["form"],
            "filed": f["filed"],
            "accn": f["accn"],
        }
    return out


def source_pack(deal: dict, release_text: str, facts: dict) -> str:
    """The text Claude sees for a deal. Identical for every workflow and run, so it can be cached."""
    lines = [
        f"DEAL FILE: {deal['buyer']} ({deal['ticker']}), announced {deal['announced']}",
        "",
        "SOURCE A. Announcement press release (Exhibit 99.1 to the buyer's Form 8-K), full text:",
        "<release>",
        release_text,
        "</release>",
        "",
        "SOURCE B. Buyer's own XBRL facts from SEC filings made on or before the announcement, in USD millions:",
    ]
    if facts:
        for key, f in facts.items():
            lines.append(
                f"- fact:{key} | {f['label']}, {f['period']} | {f['usd_m']} | {f['form']} filed {f['filed']}"
            )
    else:
        lines.append("- none available")
    return "\n".join(lines)
