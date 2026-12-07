"""The four session workflows and the Claude request for each one."""

from __future__ import annotations

MODEL = "claude-opus-5-5"
EFFORT = "medium"

# Message Batches prices for this model: half of $4 / $20 per million tokens; cache reads $0.20 list.
PRICE = {"input": 2 / 1e6, "output": 10 / 1e6, "cache_read": 0.1 / 1e6, "cache_write": 2.5 / 1e6}

WORKFLOWS = {
    "snapshot": {
        "name": "Deal snapshot",
        "prompt": "Give me the one-paragraph version of {buyer}'s announced deal: who they are buying, what it "
        "does, the headline price, how it is paid and funded, and when it is expected to close.",
        "task": "Summarize the deal for a banker who will mention it on a client call today. Cover the target and "
        "what it does, the headline price and the form of payment, how it is funded, and the expected close. "
        "Include any multiple or target financials the release states.",
    },
    "scale": {
        "name": "Size against the buyer",
        "prompt": "How big is this deal for {buyer}? Compare the price with its revenue and cash on hand.",
        "task": "Say how large the deal is for the buyer. Compare the headline price with the buyer's latest "
        "fiscal-year revenue and its latest cash balance from SOURCE B, as percentages you compute. If "
        "SOURCE B lacks a fact you need, list it in not_disclosed instead of estimating it.",
    },
    "valuation": {
        "name": "What they paid",
        "prompt": "What multiple is {buyer} paying, and on what earnings or sales figure?",
        "task": "Give the valuation the release supports: a multiple it states, or one you compute from a price "
        "and target revenue or EBITDA that it states. Name the earnings basis (for example estimated 2026 "
        "adjusted EBITDA, or net of tax benefits). If the release gives no target earnings or sales, say "
        "so in not_disclosed and do not estimate a multiple.",
    },
    "call_prep": {
        "name": "Client call angle",
        "prompt": "I cover {subsector} names. What does this deal tell me, and what should I ask a peer's CFO?",
        "task": "Write the angle a coverage banker would bring to a call with the CFO of a peer company: what the "
        "buyer says the deal does for it strategically, in one or two sentences grounded in the release, "
        "and one specific question to ask the CFO. Keep any number tied to a figure.",
    },
}

SYSTEM = """You prepare session material for bankers on an industrials M&A coverage team. Each request gives you \
one announced deal as a source pack (the buyer's press release and a few of the buyer's own XBRL facts) and one \
task. A deployment lead will put your answer in front of senior bankers, so every number must be traceable.

Rules for numbers:
- Every number in your answer text must also appear in figures, written the same way it reads in the text \
($ amounts in millions or billions, multiples like 14.6x, percentages like 12.5%). Years, dates and quarter \
names are not figures.
- kind "stated": the number comes from the release. Put in quote the exact words from the release that contain \
it, copied character for character (a phrase or sentence, not a paraphrase).
- kind "fact": the number is one of the SOURCE B facts. Put its key (for example revenue_fy) in fact, and the \
value in USD millions exactly as listed.
- kind "computed": you derived it. Put in formula an arithmetic expression over other figure ids only, such as \
"f1 / f2 * 100". Do the arithmetic carefully.
- value is in the unit given: usd_m for money in USD millions (convert billions), multiple for x, percent for %, \
count for plain counts such as locations or employees.
- Leave quote, fact or formula as an empty string when they do not apply.
- If the sources do not give something the task asks for, say so in the answer and list it in not_disclosed. \
Never estimate a number the sources do not support.

Write the answer in plain banker English, two to four sentences, no bullet points. In banker_prompt, rewrite \
the sample request so it names this deal, as the banker would type it. In follow_up, give one question the \
banker could ask next in the session."""

SCHEMA = {
    "type": "object",
    "properties": {
        "answer": {"type": "string"},
        "figures": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string", "description": "f1, f2, ..."},
                    "label": {"type": "string"},
                    "value": {"type": "number"},
                    "unit": {"type": "string", "enum": ["usd_m", "multiple", "percent", "count"]},
                    "kind": {"type": "string", "enum": ["stated", "fact", "computed"]},
                    "quote": {"type": "string"},
                    "fact": {"type": "string"},
                    "formula": {"type": "string"},
                },
                "required": ["id", "label", "value", "unit", "kind", "quote", "fact", "formula"],
                "additionalProperties": False,
            },
        },
        "not_disclosed": {"type": "array", "items": {"type": "string"}},
        "banker_prompt": {"type": "string"},
        "follow_up": {"type": "string"},
    },
    "required": ["answer", "figures", "not_disclosed", "banker_prompt", "follow_up"],
    "additionalProperties": False,
}


def sample_prompt(deal: dict, workflow: str) -> str:
    return WORKFLOWS[workflow]["prompt"].format(buyer=deal["buyer"], subsector=deal["subsector"].lower())


def request_params(deal: dict, pack: str, workflow: str) -> dict:
    """One Messages request. The pack sits in its own cached block so the four workflows share it."""
    wf = WORKFLOWS[workflow]
    task = f"Task: {wf['task']}\n\nSample request from the banker: {sample_prompt(deal, workflow)}"
    return {
        "model": MODEL,
        "max_tokens": 16000,
        "system": SYSTEM,
        "output_config": {"effort": EFFORT, "format": {"type": "json_schema", "schema": SCHEMA}},
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": pack, "cache_control": {"type": "ephemeral"}},
                    {"type": "text", "text": task},
                ],
            }
        ],
    }
