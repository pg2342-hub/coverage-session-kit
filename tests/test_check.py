from kit.check import check_output, close, evaluate, norm, numbers_in

RELEASE = """Crane Company Announces Agreement to Acquire U.S. Water Pump Business
STAMFORD, CONNECTICUT – September 14, 2026 – Crane Company (NYSE: CR) today announced an agreement
to acquire the business for $240 million in cash, representing approximately 14.6x estimated 2026 adjusted
EBITDA. The business operates 12 facilities. The transaction is expected to close in the fourth quarter of 2026."""
FACTS = {"revenue_fy": {"usd_m": 2130.5}, "cash_latest": {"usd_m": 300.0}}


def fig(fid, value, unit, kind, quote="", fact="", formula="", label=None):
    return dict(
        id=fid, label=label or fid, value=value, unit=unit, kind=kind, quote=quote, fact=fact, formula=formula
    )


def test_numbers_in_reads_units_and_skips_dates():
    got = {
        (n["unit"], round(n["value"], 3)) for n in numbers_in("$1.2 billion, 14.6x, 11.3%, 34 sites, Q3 2026")
    }
    assert got == {("usd_m", 1200.0), ("multiple", 14.6), ("percent", 11.3), ("count", 34.0)}
    assert numbers_in("on September 14, 2026") == []


def test_close_uses_displayed_precision():
    assert close(11.3, 11.26, 1)
    assert not close(11.3, 11.5, 1)
    assert close(1200, 1240, 1, 1000)  # "$1.2 billion" can stand for 1,240 million


def test_evaluate_only_arithmetic():
    assert evaluate("f1 / f2 * 100", {"f1": 240.0, "f2": 2130.5}) == 240 / 2130.5 * 100
    try:
        evaluate("__import__('os')", {})
    except ValueError:
        pass
    else:
        raise AssertionError("should reject calls")


def test_ready_when_everything_traces():
    out = {
        "answer": "Crane is paying $240 million, about 14.6x estimated 2026 adjusted EBITDA, or 11.3% of its revenue.",
        "figures": [
            fig("f1", 240, "usd_m", "stated", quote="to acquire the business for $240 million in cash"),
            fig("f2", 14.6, "multiple", "stated", quote="approximately 14.6x estimated 2026 adjusted EBITDA"),
            fig("f3", 2130.5, "usd_m", "fact", fact="revenue_fy"),
            fig("f4", 11.3, "percent", "computed", formula="f1 / f3 * 100"),
        ],
    }
    r = check_output(out, RELEASE, FACTS)
    assert r["status"] == "ready", r["reasons"]
    assert r["checked"] == 4


def test_curly_quotes_and_dashes_still_match():
    out = {
        "answer": "",
        "figures": [
            fig(
                "f1",
                240,
                "usd_m",
                "stated",
                quote="CONNECTICUT - September 14, 2026 - Crane Company (NYSE: CR) today announced an agreement to acquire the business for $240 million",
            )
        ],
    }
    assert check_output(out, RELEASE, FACTS)["status"] == "ready"


def test_held_for_paraphrased_quote_wrong_fact_bad_math_and_loose_number():
    out = {
        "answer": "Crane pays $240 million for a business with 15 facilities.",
        "figures": [
            fig("f1", 240, "usd_m", "stated", quote="buying it for $240 million"),
            fig("f2", 2200, "usd_m", "fact", fact="revenue_fy"),
            fig("f3", 12.0, "percent", "computed", formula="f1 / f2 * 100"),
        ],
    }
    r = check_output(out, RELEASE, FACTS)
    assert r["status"] == "held"
    text = " | ".join(r["reasons"])
    assert "quote not found" in text
    assert "differs from the filing" in text
    assert "unknown or unchecked input" in text  # f3 leans on figures that failed
    assert "15" in r["loose_numbers"] and "$240 million" in r["loose_numbers"]


def test_wrong_arithmetic_is_caught():
    out = {
        "answer": "",
        "figures": [
            fig("f1", 240, "usd_m", "stated", quote="for $240 million in cash"),
            fig("f2", 300.0, "usd_m", "fact", fact="cash_latest"),
            fig("f3", 90.0, "percent", "computed", formula="f1 / f2 * 100"),
        ],
    }
    r = check_output(out, RELEASE, FACTS)
    assert r["status"] == "held" and "arithmetic" in r["reasons"][0]


def test_norm_collapses_whitespace_and_quotes():
    assert norm("Crane’s  \n deal") == "crane's deal"


def test_spelled_counts_and_hyphenated_numbers_in_quotes():
    assert any(n["unit"] == "count" and n["value"] == 8 for n in numbers_in("a chain with eight locations"))
    assert any(n["value"] == 180 for n in numbers_in("subject to a 180-day lock-up"))
    assert numbers_in("filed 2026-10-19") == []
    assert all(n["unit"] != "count" for n in numbers_in("one of the largest", words=False))


def test_dates_and_time_spans_are_not_figures():
    assert numbers_in("At 30 June 2026 it held", words=False) == []
    assert numbers_in("for the trailing 12 months and a 180-day lock-up", words=False) == []
    assert [n["value"] for n in numbers_in("with 34 locations", words=False)] == [34.0]
