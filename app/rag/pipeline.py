"""One question -> retrieve (MiniLM + ChromaDB) -> refuse or ask the served Qwen model -> answer + citations."""
from __future__ import annotations

import time

from . import llm_client, prompting, store


def answer(question: str, top_k: int = 3, min_score: float = prompting.DEFAULT_MIN_SCORE,
           max_new_tokens: int | None = None, generate=llm_client.generate, search=store.search) -> dict:
    t0 = time.perf_counter()
    hits = search(question, k=top_k)
    t_ret = time.perf_counter() - t0
    result = {"question": question, "hits": hits, "retrieval_s": round(t_ret, 3),
              "best_score": max((h["score"] for h in hits), default=0.0)}
    if prompting.should_refuse(hits, min_score):
        result.update(answer=prompting.REFUSAL, refused=True, reason="low_similarity",
                      citations=[], llm_s=0.0, generated_tokens=0)
        return result
    context = prompting.format_context(hits)
    t1 = time.perf_counter()
    out = generate(question, context, max_new_tokens)
    refused = bool(out.get("refused")) or prompting.is_refusal(out["answer"])
    result.update(answer=out["answer"], refused=refused, reason="model" if refused else "answered",
                  citations=[] if refused else prompting.citations(hits, min_score),
                  llm_s=round(time.perf_counter() - t1, 2),
                  generated_tokens=out.get("generated_tokens", 0), context=context)
    return result
