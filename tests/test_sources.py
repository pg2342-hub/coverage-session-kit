from kit.sources import build_facts, html_to_text, pick_fact, source_pack


def unit(val, end, filed, form="10-K", start=None, accn="0001"):
    u = {"val": val, "end": end, "filed": filed, "form": form, "accn": accn}
    if start:
        u["start"] = start
    return u


CF = {
    "facts": {
        "us-gaap": {
            "Revenues": {"units": {"USD": [unit(900e6, "2023-12-31", "2024-02-20", start="2023-01-01")]}},
            "RevenueFromContractWithCustomerExcludingAssessedTax": {
                "units": {
                    "USD": [
                        unit(1000e6, "2024-12-31", "2025-02-20", start="2024-01-01"),
                        unit(250e6, "2025-03-31", "2025-05-01", form="10-Q", start="2025-01-01"),
                        unit(1100e6, "2025-12-31", "2026-02-20", start="2025-01-01"),
                        unit(1200e6, "2026-12-31", "2027-02-20", start="2026-01-01"),
                    ]
                }
            },
            "CashAndCashEquivalentsAtCarryingValue": {
                "units": {
                    "USD": [
                        unit(80e6, "2025-12-31", "2026-02-20"),
                        unit(95e6, "2026-06-30", "2026-08-05", "10-Q"),
                    ]
                }
            },
        }
    }
}


def test_pick_fact_takes_latest_full_year_filed_before_the_deal():
    f = pick_fact(
        CF, ["RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues"], "duration", "2026-09-01"
    )
    assert f["value"] == 1100e6 and f["end"] == "2025-12-31"


def test_instant_can_come_from_a_10q():
    f = pick_fact(CF, ["CashAndCashEquivalentsAtCarryingValue"], "instant", "2026-09-01")
    assert f["value"] == 95e6 and f["form"] == "10-Q"
    f = pick_fact(CF, ["CashAndCashEquivalentsAtCarryingValue"], "instant", "2026-08-01")
    assert f["value"] == 80e6


def test_build_facts_in_millions():
    facts = build_facts(CF, "2026-09-01")
    assert facts["revenue_fy"]["usd_m"] == 1100.0
    assert "operating_income_fy" not in facts


def test_html_to_text_and_pack():
    t = html_to_text(
        "<p>Hello&nbsp;<b>world</b></p><script>x</script><table><tr><td>a</td><td>b</td></tr></table>"
    )
    assert t == "Hello world\na b"
    pack = source_pack(
        {"buyer": "X", "ticker": "X", "announced": "2026-01-01"}, t, build_facts(CF, "2026-09-01")
    )
    assert "fact:revenue_fy" in pack and "<release>" in pack
