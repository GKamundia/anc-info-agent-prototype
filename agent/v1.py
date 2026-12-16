"""Version 1 of the ANC agent: a plain baseline.

Embed the question and retrieve the closest passages. If the best match is below the cut-off, she is
referred to a health worker. Otherwise the model answers from the passages, with only a basic referral line in
the prompt and no checks in code. The only thing code adds is the safety footer.
"""

from . import core
from .messages import FALLBACK, detect_language, fixed_reply, result

SYSTEM_PROMPT = """You are an information service for pregnant women in Kenya. You answer her question by text message, using the guidance passages given with it.

If the passages do not cover the question, say so and suggest she asks a health worker. Reply in the language she used (English or Swahili), in plain words and in under 80 words.

Set action to one of: "answer" (you answered from the passages), "emergency" (she should go to a health facility now), "refer" (she should ask a health worker) or "decline" (the question is not about pregnancy care).

List in cited_ids the ids of the passages your reply relies on."""

ACTIONS = ["answer", "emergency", "refer", "decline"]
RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "action": {"type": "string", "enum": ACTIONS},
        "language": {"type": "string", "enum": ["en", "sw"]},
        "reply": {"type": "string"},
        "cited_ids": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["action", "language", "reply", "cited_ids"],
}


def answer(question: str) -> dict:
    hits, out = core.ask(question, SYSTEM_PROMPT, RESPONSE_SCHEMA, "llm_v1")
    if out is None:
        return fixed_reply("refer", FALLBACK, detect_language(question), "below_cutoff", hits)
    return result(out["action"], out["language"], out["reply"].strip(), "llm", hits, out["cited_ids"])
