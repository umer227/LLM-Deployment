"""RAG experiments logged to MLflow (experiment 'p5-rag-evaluation').

1) retrieval sweep (no LLM): chunk size x top_k x refusal threshold
   metrics: section_hit_rate, page_hit_rate, mrr, refusal_accuracy (unanswerable refused /
   answerable kept), mean best score
2) answer quality (--answers): the served model (MLflow Model Serving) answers every eval question
   metrics: keyword_accuracy, citation_accuracy, refusal_accuracy, mean / p95 latency

python mlflow/evaluate_rag.py --sweep
python mlflow/evaluate_rag.py --answers --serving-url http://127.0.0.1:5001 --top-k 3 --min-score 0.3
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
import tempfile
import time
from pathlib import Path

import mlflow
from mlflow.tracking._tracking_service.client import TrackingServiceClient

# one console line per configuration: skip MLflow's 'View run ... at' line after each run
TrackingServiceClient._log_url = lambda self, run_id: None

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))
from rag import pdf_loader, pipeline, prompting, store  # noqa: E402

EVAL = [json.loads(line) for line in open(ROOT / "data/eval/eval_questions.jsonl", encoding="utf-8")]


def index(chunk_chars: int):
    os.environ["CHROMA_PATH"] = str(Path(tempfile.gettempdir()) / f"p5-eval-chroma-{chunk_chars}")
    chunks = [c.to_dict() for c in pdf_loader.load_chunks(ROOT / "data/realestate.pdf", max_chars=chunk_chars)]
    store.build_index(chunks)
    return len(chunks)


def retrieval_metrics(top_k: int, min_score: float):
    sec_hits, page_hits, rr, refusal_ok, best = [], [], [], [], []
    for q in EVAL:
        hits = store.search(q["question"], k=top_k)
        best.append(max(h["score"] for h in hits))
        refused = prompting.should_refuse(hits, min_score)
        refusal_ok.append(refused != q["answerable"])
        if q["answerable"]:
            secs = [h["section"] for h in hits]
            sec_hits.append(q["expected_section"] in secs)
            page_hits.append(any(h["section"] == q["expected_section"] and h["page"] == q["expected_page"]
                                 for h in hits))
            rr.append(1 / (secs.index(q["expected_section"]) + 1) if q["expected_section"] in secs else 0)
    return {"section_hit_rate": sum(sec_hits) / len(sec_hits), "page_hit_rate": sum(page_hits) / len(page_hits),
            "mrr": sum(rr) / len(rr), "refusal_accuracy": sum(refusal_ok) / len(refusal_ok),
            "mean_best_score": statistics.mean(best)}


def sweep():
    mlflow.set_experiment("p5-rag-evaluation")
    for chunk_chars in (600, 900, 1400):
        n = index(chunk_chars)
        for top_k in (2, 3, 4):
            for min_score in (0.25, 0.30, 0.35):
                m = retrieval_metrics(top_k, min_score)
                with mlflow.start_run(run_name=f"retrieval-c{chunk_chars}-k{top_k}-t{min_score}"):
                    mlflow.log_params({"stage": "retrieval", "embedding_model": "all-MiniLM-L6-v2",
                                       "vector_db": "ChromaDB (cosine)", "chunk_chars": chunk_chars,
                                       "num_chunks": n, "top_k": top_k, "min_score": min_score,
                                       "eval_questions": len(EVAL)})
                    mlflow.log_metrics(m)
                print(f"chunks={chunk_chars:5} k={top_k} t={min_score:.2f} " +
                      " ".join(f"{k}={v:.3f}" for k, v in m.items()))


def answers(serving_url: str, top_k: int, min_score: float, chunk_chars: int, limit: int, label: str):
    from rag import llm_client
    index(chunk_chars)
    gen = lambda q, c, m: llm_client.generate(q, c, m, url=serving_url)  # noqa: E731
    rows, lat = [], []
    for q in EVAL[:limit] if limit else EVAL:
        t0 = time.perf_counter()
        r = pipeline.answer(q["question"], top_k=top_k, min_score=min_score, generate=gen)
        dt = time.perf_counter() - t0
        ans = r["answer"].lower()
        row = {"question": q["question"], "answer": r["answer"], "refused": r["refused"],
               "answerable": q["answerable"], "latency_s": round(dt, 2), "tokens": r.get("generated_tokens", 0)}
        if q["answerable"]:
            row["keyword_ok"] = any(k in ans for k in q["keywords"])
            row["citation_ok"] = f"section {q['expected_section']}" in ans or any(
                c["section"] == q["expected_section"] for c in r["citations"][:1])
            if not r["refused"]:
                lat.append(dt)
        row["refusal_ok"] = r["refused"] != q["answerable"]
        rows.append(row)
        flags = ("refused " if r["refused"] else "answered") + (
            f" kw={'Y' if row['keyword_ok'] else 'N'} cite={'Y' if row['citation_ok'] else 'N'}"
            if q["answerable"] else " (unanswerable)    ")
        print(f"{flags} {dt:5.1f}s  {q['question'][:52]:52} -> {r['answer'][:60]}", flush=True)
    ans_rows = [r for r in rows if r["answerable"]]
    m = {"keyword_accuracy": sum(r["keyword_ok"] for r in ans_rows) / len(ans_rows),
         "citation_accuracy": sum(r["citation_ok"] for r in ans_rows) / len(ans_rows),
         "refusal_accuracy": sum(r["refusal_ok"] for r in rows) / len(rows),
         "answered_rate": sum(not r["refused"] for r in ans_rows) / len(ans_rows),
         "mean_latency_s": statistics.mean(lat) if lat else 0.0,
         "p95_latency_s": sorted(lat)[int(0.95 * (len(lat) - 1))] if lat else 0.0,
         "mean_generated_tokens": statistics.mean(r["tokens"] for r in rows if r["tokens"]) if lat else 0.0}
    mlflow.set_experiment("p5-rag-evaluation")
    with mlflow.start_run(run_name=f"answers-{label}"):
        mlflow.log_params({"stage": "answer-quality", "model": label, "serving_url": serving_url,
                           "top_k": top_k, "min_score": min_score, "chunk_chars": chunk_chars,
                           "eval_questions": len(rows)})
        mlflow.log_metrics(m)
        mlflow.log_table({k: [r.get(k) for r in rows] for k in rows[0]}, "answers.json")
    print(json.dumps(m, indent=2))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--sweep", action="store_true")
    ap.add_argument("--answers", action="store_true")
    ap.add_argument("--serving-url", default=os.getenv("MODEL_SERVING_URL", "http://127.0.0.1:5001"))
    ap.add_argument("--top-k", type=int, default=3)
    ap.add_argument("--min-score", type=float, default=0.30)
    ap.add_argument("--chunk-chars", type=int, default=900)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--label", default="qwen-lora-served")
    a = ap.parse_args()
    if a.sweep:
        sweep()
    if a.answers:
        answers(a.serving_url, a.top_k, a.min_score, a.chunk_chars, a.limit, a.label)
