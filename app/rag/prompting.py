"""Context formatting, refusal rule and citations (shared by the app, evaluation and training data)."""
from __future__ import annotations

REFUSAL = ("I'm sorry, I can only answer questions about the Punjab Protection of Ownership of "
           "Immovable Property Act 2025, and I could not find this in the document.")

# below this cosine similarity the best chunk is considered unrelated -> refuse without calling the LLM
DEFAULT_MIN_SCORE = 0.30


def label(hit: dict) -> str:
    sec = str(hit["section"])
    if sec.isdigit():
        return f"Section {sec} - {hit['heading']}, page {hit['page']}"
    return f"{hit['heading']}, page {hit['page']}"


def format_context(hits: list[dict], max_chars: int = 2400) -> str:
    """Numbered context blocks; the model cites them by section and page."""
    blocks, used = [], 0
    for h in hits:
        block = f"[{label(h)}]\n{h['text'].strip()}"
        if used + len(block) > max_chars and blocks:
            break
        blocks.append(block)
        used += len(block)
    return "\n\n".join(blocks)


def should_refuse(hits: list[dict], min_score: float = DEFAULT_MIN_SCORE) -> bool:
    return not hits or max(h["score"] for h in hits) < min_score


def is_refusal(answer: str) -> bool:
    a = answer.lower()
    return ("could not find this in the document" in a or "i can only answer questions about" in a
            or "not mentioned in the" in a or "does not contain" in a)


def citations(hits: list[dict], min_score: float = DEFAULT_MIN_SCORE) -> list[dict]:
    """Unique (section, page) citations of the chunks used, best first."""
    seen, out = set(), []
    for h in sorted(hits, key=lambda x: -x["score"]):
        key = (h["section"], h["page"])
        if key in seen or h["score"] < min_score:
            continue
        seen.add(key)
        out.append({"label": label(h), "section": h["section"], "page": h["page"],
                    "score": h["score"], "snippet": h["text"][:300]})
    return out
