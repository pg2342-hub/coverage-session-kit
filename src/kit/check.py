"""Code checks on every answer before it goes into a session kit.

An answer is ready only if every figure traces to its source and every number in the text is one of those
figures. Anything else is held back with the reason, for a person to look at.
"""

from __future__ import annotations

import ast
import operator
import re
import unicodedata

_SUBS = {
    "‘": "'",
    "’": "'",
    "“": '"',
    "”": '"',
    "–": "-",
    "—": "-",
    "−": "-",
    " ": " ",
}


def norm(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    for a, b in _SUBS.items():
        text = text.replace(a, b)
    return re.sub(r"\s+", " ", text).strip().lower()


_NUM = r"(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d+))?"
_MONEY = re.compile(r"\$\s?" + _NUM + r"\s*(million|billion|thousand|[mbk]\b)?", re.I)
_MULT = re.compile(_NUM + r"\s*(?:x\b|times\b)", re.I)
_PCT = re.compile(_NUM + r"\s*(?:%|percent\b)", re.I)
_PLAIN = re.compile(r"(?<![\w$.])" + _NUM + r"(?![\w%])")
_WORD_VALUES = {
    w: i
    for i, w in enumerate(
        "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
        "seventeen eighteen nineteen twenty".split()
    )
}
# Spelled-out counts are read in quotes (a release may say "eight locations"); in the answer text they are
# words, not figures, so check_output reads answer numbers without them.
_WORDS = re.compile(r"\b(" + "|".join(_WORD_VALUES) + r")\b", re.IGNORECASE)
_MONTHS = "january|february|march|april|may|june|july|august|september|october|november|december"
_SCALE = {"billion": 1000.0, "b": 1000.0, "million": 1.0, "m": 1.0, "thousand": 0.001, "k": 0.001, None: 1e-6}


def _num(whole: str, frac: str | None) -> tuple[float, int]:
    s = whole.replace(",", "") + ("." + frac if frac else "")
    return float(s), len(frac) if frac else 0


def numbers_in(text: str, words: bool = True) -> list[dict]:
    """Numbers with their unit as written; money in USD millions; years and dates left out.

    words=True reads a quote (spelled-out counts and lengths of time count). words=False reads answer text.
    """
    found: list[dict] = []
    taken: list[tuple[int, int]] = []

    def free(m: re.Match) -> bool:
        return not any(m.start() < e and s < m.end() for s, e in taken)

    for m in _MONEY.finditer(text):
        v, d = _num(m.group(1), m.group(2))
        scale_word = (m.group(3) or "").lower() or None
        scale = _SCALE[scale_word]
        found.append({"unit": "usd_m", "value": v * scale, "decimals": d, "scale": scale, "text": m.group(0)})
        taken.append(m.span())
    for rx, unit in ((_PCT, "percent"), (_MULT, "multiple")):
        for m in rx.finditer(text):
            if free(m):
                v, d = _num(m.group(1), m.group(2))
                found.append({"unit": unit, "value": v, "decimals": d, "scale": 1.0, "text": m.group(0)})
                taken.append(m.span())
    for m in _PLAIN.finditer(text):
        if not free(m):
            continue
        v, d = _num(m.group(1), m.group(2))
        if d == 0 and 1900 <= v <= 2100:
            continue  # a year
        before = text[max(0, m.start() - 12) : m.start()].lower()
        after = text[m.end() : m.end() + 12]
        if re.search(r"(\b(q|fy|h)|\bquarter\s|\d[-/])$", before) or re.match(r"[-/]\d", after):
            continue  # Q3, FY25, dates such as 10-19 or 2026-10
        if re.search(rf"({_MONTHS})\s*$", before) or re.match(rf"\s+({_MONTHS})\b", after, re.IGNORECASE):
            continue  # a day of the month, written either way round
        if not words and re.match(
            r"[\s-]+(day|days|week|weeks|month|months|year|years)\b", after, re.IGNORECASE
        ):
            continue  # a length of time (trailing 12 months, a 180-day lock-up) is not a figure
        found.append({"unit": "count", "value": v, "decimals": d, "scale": 1.0, "text": m.group(0)})
    for m in _WORDS.finditer(text) if words else ():
        if free(m):
            found.append(
                {
                    "unit": "count",
                    "value": float(_WORD_VALUES[m.group(1).lower()]),
                    "decimals": 0,
                    "scale": 1.0,
                    "text": m.group(0),
                }
            )
    return found


def close(a: float, b: float, decimals: int = 2, scale: float = 1.0) -> bool:
    """True if `a` written with `decimals` places (in units of `scale`) is a fair rounding of `b`."""
    half_step = 0.5 * (10**-decimals) * scale
    return abs(a - b) <= max(half_step + 1e-9, 0.005 * abs(b))


_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv}


def evaluate(formula: str, env: dict[str, float]) -> float:
    """Arithmetic over figure ids and numbers. Anything else is rejected."""

    def ev(node):
        if isinstance(node, ast.Expression):
            return ev(node.body)
        if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
            return _OPS[type(node.op)](ev(node.left), ev(node.right))
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            return -ev(node.operand)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return float(node.value)
        if isinstance(node, ast.Name):
            if node.id not in env:
                raise ValueError(f"unknown or unchecked input {node.id}")
            return env[node.id]
        raise ValueError("formula uses something other than arithmetic")

    return ev(ast.parse(formula, mode="eval"))


def check_output(out: dict, release: str, facts: dict) -> dict:
    """Check one structured answer. Returns status, per-figure results and the reasons for any hold."""
    rel = norm(release)
    figs = {f["id"]: f for f in out.get("figures", [])}
    results: dict[str, dict] = {}
    good: dict[str, float] = {}

    def record(fid: str, ok: bool, why: str = "") -> None:
        results[fid] = {"ok": ok, "why": why}
        if ok:
            good[fid] = figs[fid]["value"]

    for fid, f in figs.items():
        if f["kind"] == "stated":
            q = norm(f["quote"])
            if not q or q not in rel:
                record(fid, False, "quote not found in the release")
                continue
            cands = [n for n in numbers_in(f["quote"]) if n["unit"] == f["unit"]]
            if not any(close(f["value"], n["value"], 6) for n in cands):
                record(fid, False, "value not in its quote")
                continue
            record(fid, True)
        elif f["kind"] == "fact":
            fact = facts.get(f["fact"])
            if fact is None:
                record(fid, False, f"no filing fact named {f['fact'] or '(blank)'}")
            elif f["unit"] != "usd_m" or not close(f["value"], fact["usd_m"], 1):
                record(fid, False, "value differs from the filing")
            else:
                record(fid, True)

    pending = [fid for fid, f in figs.items() if f["kind"] == "computed"]
    for _ in range(len(pending) + 1):
        for fid in list(pending):
            f = figs[fid]
            names = set(re.findall(r"[A-Za-z_]\w*", f["formula"]))
            if any(n in figs and n not in results for n in names):
                continue  # depends on a figure not checked yet
            pending.remove(fid)
            try:
                v = evaluate(f["formula"], good)
            except (ValueError, SyntaxError, ZeroDivisionError) as e:
                record(fid, False, f"formula: {e}")
                continue
            if close(f["value"], v, 1):
                record(fid, True)
            else:
                record(fid, False, f"arithmetic: {f['formula']} is {v:,.2f}, not {f['value']:,}")
    for fid in pending:
        record(fid, False, "formula: circular inputs")

    loose: list[str] = []
    for n in numbers_in(out.get("answer", ""), words=False):
        match = any(
            figs[fid]["unit"] == n["unit"] and close(n["value"], good[fid], n["decimals"], n["scale"])
            for fid in good
        )
        if not match:
            loose.append(n["text"].strip())

    reasons = [f"{figs[fid]['label']}: {r['why']}" for fid, r in results.items() if not r["ok"]]
    reasons += [f"number in the answer with no checked figure: {t}" for t in loose]
    return {
        "status": "ready" if not reasons else "held",
        "figures": results,
        "loose_numbers": loose,
        "reasons": reasons,
        "checked": sum(1 for r in results.values() if r["ok"]),
        "total": len(results),
    }
