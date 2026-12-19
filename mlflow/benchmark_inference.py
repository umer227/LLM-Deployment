"""Benchmark Qwen2.5-1.5B-Instruct on this CPU: memory + speed for bf16 and int8-dynamic weights.
Logged to MLflow experiment 'p5-inference-benchmark' (when MLFLOW_TRACKING_URI is set).

python mlflow/benchmark_inference.py --mode bf16
python mlflow/benchmark_inference.py --mode int8-dynamic
"""
import argparse
import os
import sys
import time
from pathlib import Path

import psutil
import torch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "mlflow"))
from p5_model.qwen_pyfunc import build_messages  # noqa: E402

CONTEXT = ("[Section 4 - Illegal possession, page 3]\n4. Illegal possession.- An accused who, whether himself or "
           "through any other accused, obtains or retains possession of any immovable property without lawful "
           "authority or lawful means or through fraud, deceit, cheating, dishonesty, forgery, misrepresentation, "
           "intimidation, force, coercion or any other illegal means, shall be guilty of an offence, which shall be "
           "punished with imprisonment for a term which may extend to ten years but not less than five years or "
           "with fine which may extend to ten million rupees or with both.")
QUESTION = "What is the punishment for illegal possession?"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["bf16", "fp32"], default="bf16")
    ap.add_argument("--tokens", type=int, default=48)
    ap.add_argument("--base", default=str(ROOT / ".cache/models/Qwen2.5-1.5B-Instruct"))
    a = ap.parse_args()
    from transformers import AutoModelForCausalLM, AutoTokenizer
    torch.set_num_threads(4)
    proc = psutil.Process()
    t0 = time.perf_counter()
    tok = AutoTokenizer.from_pretrained(a.base)
    dtype = torch.float32 if a.mode == "fp32" else torch.bfloat16
    model = AutoModelForCausalLM.from_pretrained(a.base, torch_dtype=dtype, low_cpu_mem_usage=True)
    model.eval()
    load_s = time.perf_counter() - t0
    rss_load = proc.memory_info().rss / 2**30
    ids = tok(tok.apply_chat_template(build_messages(QUESTION, CONTEXT), tokenize=False,
                                      add_generation_prompt=True), return_tensors="pt")
    with torch.inference_mode():
        t1 = time.perf_counter()
        out = model.generate(**ids, max_new_tokens=a.tokens, do_sample=False, pad_token_id=tok.eos_token_id)
        gen_s = time.perf_counter() - t1
    n = out.shape[1] - ids["input_ids"].shape[1]
    ans = tok.decode(out[0, ids["input_ids"].shape[1]:], skip_special_tokens=True)
    res = {"load_s": load_s, "rss_after_load_gb": rss_load, "rss_peak_gb": proc.memory_info().rss / 2**30,
           "prompt_tokens": ids["input_ids"].shape[1], "new_tokens": n, "generate_s": gen_s,
           "tokens_per_s": n / gen_s}
    print(a.mode, {k: round(v, 2) if isinstance(v, float) else v for k, v in res.items()})
    print("ANSWER:", ans)
    if os.getenv("MLFLOW_TRACKING_URI"):
        import mlflow
        mlflow.set_experiment("p5-inference-benchmark")
        with mlflow.start_run(run_name=f"qwen-{a.mode}"):
            mlflow.log_params({"mode": a.mode, "cpu": "i7-7700HQ 4C/8T", "threads": 4, "max_new_tokens": a.tokens})
            mlflow.log_metrics(res)
            mlflow.log_text(ans, "answer.txt")


if __name__ == "__main__":
    main()
