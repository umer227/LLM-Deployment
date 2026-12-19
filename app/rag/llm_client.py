"""Client for the MLflow-served Qwen model (POST /invocations)."""
from __future__ import annotations

import os

import requests

SERVING_URL = os.getenv("MODEL_SERVING_URL", "http://127.0.0.1:5001")
TIMEOUT = float(os.getenv("MODEL_TIMEOUT_S", "600"))


def build_payload(question: str, context: str, max_new_tokens: int | None = None) -> dict:
    rec = {"question": question, "context": context}
    if max_new_tokens:
        rec["max_new_tokens"] = int(max_new_tokens)
    return {"dataframe_records": [rec]}


def parse_response(body: dict) -> dict:
    """MLflow returns {"predictions": [ {...} ]}."""
    preds = body.get("predictions", body)
    if isinstance(preds, list):
        preds = preds[0]
    if not isinstance(preds, dict) or "answer" not in preds:
        raise ValueError(f"unexpected model response: {str(body)[:200]}")
    return preds


def generate(question: str, context: str, max_new_tokens: int | None = None,
             url: str = SERVING_URL) -> dict:
    r = requests.post(f"{url.rstrip('/')}/invocations", json=build_payload(question, context, max_new_tokens),
                      timeout=TIMEOUT)
    r.raise_for_status()
    return parse_response(r.json())


def healthy(url: str = SERVING_URL) -> bool:
    try:
        return requests.get(f"{url.rstrip('/')}/ping", timeout=5).status_code == 200
    except requests.RequestException:
        return False
