"""Prometheus metrics of the Streamlit app (exposed on METRICS_PORT, default 8000)."""
from __future__ import annotations

import os
import threading

from prometheus_client import Counter, Gauge, Histogram, start_http_server

QUERIES = Counter("p5_app_queries_total", "Questions asked in the Streamlit app", ["outcome"])
LATENCY = Histogram("p5_app_request_latency_seconds", "End-to-end answer time",
                    buckets=(0.5, 1, 2, 5, 10, 20, 30, 60, 120, 300))
RETRIEVAL = Histogram("p5_app_retrieval_seconds", "Embedding + ChromaDB search time",
                      buckets=(0.01, 0.05, 0.1, 0.25, 0.5, 1, 2, 5))
BEST_SCORE = Histogram("p5_app_retrieval_best_score", "Cosine similarity of the best chunk",
                       buckets=(0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0))
UP = Gauge("p5_app_up", "1 while the Streamlit app process is running")
DEPS = Gauge("p5_app_dependency_up", "Health of app dependencies (1 up, 0 down)", ["dependency"])

_lock = threading.Lock()
_started = False


def _probe_loop(interval: float = 15.0):
    """Health of ChromaDB, MLflow model serving and the MLflow tracking server, every 15 s."""
    import time

    import requests
    targets = {
        "chromadb": f"http://{os.getenv('CHROMA_HOST', '127.0.0.1')}:{os.getenv('CHROMA_PORT', '8000')}/api/v1/heartbeat",
        "model_serving": os.getenv("MODEL_SERVING_URL", "http://127.0.0.1:5001").rstrip("/") + "/ping",
        "mlflow": os.getenv("MLFLOW_URL", "http://p5-mlflow:5000").rstrip("/") + "/health",
    }
    while True:
        for name, url in targets.items():
            try:
                ok = requests.get(url, timeout=5).status_code == 200
            except requests.RequestException:
                ok = False
            DEPS.labels(name).set(1 if ok else 0)
        time.sleep(interval)


def start(port: int | None = None) -> bool:
    """Start the metrics HTTP server once per process (Streamlit re-runs the script on every click)."""
    global _started
    with _lock:
        if _started:
            return False
        start_http_server(int(port or os.getenv("METRICS_PORT", "8000")))
        UP.set(1)
        threading.Thread(target=_probe_loop, daemon=True, name="p5-health-probe").start()
        _started = True
        return True


def record(result: dict, seconds: float):
    if result.get("error"):
        QUERIES.labels("error").inc()
        return
    QUERIES.labels("refused" if result.get("refused") else "answered").inc()
    LATENCY.observe(seconds)
    RETRIEVAL.observe(result.get("retrieval_s", 0))
    BEST_SCORE.observe(result.get("best_score", 0))
