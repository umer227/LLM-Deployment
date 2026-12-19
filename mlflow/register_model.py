"""Package Qwen2.5-1.5B-Instruct + the LoRA adapter as an MLflow pyfunc model and register it
in the MLflow Model Registry as 'p5-qwen-realestate' (alias 'production').

The PEFT adapter of the training run is converted to a GGUF LoRA adapter with llama.cpp's
convert_lora_to_gguf.py, so the serving container (llama.cpp, Qwen GGUF Q4_K_M) can apply it.

python mlflow/register_model.py --lora-run-id <run id of train_lora.py>
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import mlflow
import pandas as pd
from mlflow.models import infer_signature
from mlflow.tracking import MlflowClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "mlflow"))
os.environ["P5_LAZY_LOAD"] = "1"          # see QwenRagModel.load_context
from p5_model.qwen_pyfunc import QwenRagModel  # noqa: E402

MODEL_NAME = "p5-qwen-realestate"
QWEN_REVISION = "989aa7980e4cf806f80c7fef2b1adb7bc71aa306"
GGUF_REVISION = "91cad51170dc346986eccefdc2dd33a9da36ead9"       # Qwen/Qwen2.5-1.5B-Instruct-GGUF
LLAMA_CPP = Path(os.getenv("LLAMA_CPP_DIR", ROOT / ".cache/llama-src/llama_cpp_python-0.3.38/vendor/llama.cpp"))
HF_BASE = ROOT / ".cache/models/Qwen2.5-1.5B-Instruct"

PIP = ["mlflow-skinny==2.22.2", "llama-cpp-python==0.3.38", "pandas"]


def convert_to_gguf(adapter_dir: str, out: Path) -> Path:
    cmd = [sys.executable, str(LLAMA_CPP / "convert_lora_to_gguf.py"), "--base", str(HF_BASE),
           "--outtype", "f16", "--outfile", str(out), adapter_dir]
    print("$", " ".join(cmd), flush=True)
    subprocess.run(cmd, check=True)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lora-run-id", default=None, help="MLflow run of train_lora.py (default: outputs/last_lora_run.txt)")
    ap.add_argument("--max-new-tokens", type=int, default=96)
    ap.add_argument("--alias", default="production")
    a = ap.parse_args()

    run_id = a.lora_run_id or (ROOT / "outputs" / "last_lora_run.txt").read_text().strip()
    client = MlflowClient()
    tmp = Path(tempfile.mkdtemp(prefix="p5-reg-"))
    adapter = mlflow.artifacts.download_artifacts(run_id=run_id, artifact_path="lora_adapter", dst_path=str(tmp))
    lora_run = client.get_run(run_id)

    lora_gguf = convert_to_gguf(adapter, tmp / "p5-lora-f16.gguf")
    cfg = {"backend": "llama.cpp",
           "base_gguf": "/models/Qwen2.5-1.5B-Instruct-GGUF/qwen2.5-1.5b-instruct-q4_k_m.gguf",
           "base_gguf_repo": "Qwen/Qwen2.5-1.5B-Instruct-GGUF", "base_gguf_revision": GGUF_REVISION,
           "base_model": "Qwen/Qwen2.5-1.5B-Instruct", "revision": QWEN_REVISION, "n_ctx": 2048,
           "max_new_tokens": a.max_new_tokens, "threads": 4,
           "lora_run_id": run_id, "lora_rank": lora_run.data.params.get("lora_rank")}
    cfg_file = tmp / "config.json"
    cfg_file.write_text(json.dumps(cfg, indent=2))

    example = pd.DataFrame([{"question": "What is the punishment for illegal possession?",
                             "context": "[Section 4 - Illegal possession, page 3]\n... imprisonment ... ten years ..."}])
    out_example = [{"answer": "Imprisonment up to ten years. [Section 4, page 3]", "refused": False,
                    "generated_tokens": 12, "latency_s": 3.2}]
    signature = infer_signature(example, out_example)

    mlflow.set_experiment("p5-model-registry")
    with mlflow.start_run(run_name="register-qwen-lora") as run:
        mlflow.log_params({"lora_run_id": run_id, "backend": "llama.cpp", "base_weights": "GGUF Q4_K_M",
                           "base_model": cfg["base_model"], "revision": QWEN_REVISION,
                           "max_new_tokens": a.max_new_tokens})
        mlflow.log_metric("lora_gguf_mb", lora_gguf.stat().st_size / 2**20)
        info = mlflow.pyfunc.log_model(
            artifact_path="model", python_model=QwenRagModel(),
            artifacts={"config": str(cfg_file), "lora_adapter": adapter, "lora_gguf": str(lora_gguf)},
            code_paths=[str(ROOT / "mlflow" / "p5_model")],
            # explicit signature and no input_example: with an example MLflow loads the model on the
            # host to validate it, and the llama.cpp backend only runs inside the Linux serving image
            pip_requirements=PIP, signature=signature,
            registered_model_name=MODEL_NAME)
        mlflow.log_dict({"dataframe_records": example.to_dict(orient="records")}, "model/serving_input_example.json")
        mv = client.get_model_version(MODEL_NAME, info.registered_model_version)
        client.set_registered_model_alias(MODEL_NAME, a.alias, mv.version)
        client.update_registered_model(MODEL_NAME, description=(
            "Qwen2.5-1.5B-Instruct (Hugging Face, Apache-2.0; served as GGUF Q4_K_M on llama.cpp) + LoRA adapter fine-tuned on Q&A pairs from the "
            "Punjab Protection of Ownership of Immovable Property Act 2025. Input: question + retrieved context; "
            "output: answer with [Section, page] citation or a refusal."))
        client.update_model_version(MODEL_NAME, mv.version,
                                    description=f"LoRA run {run_id}; served with llama.cpp on Qwen GGUF Q4_K_M")
        for k, v in {"base_model": "Qwen/Qwen2.5-1.5B-Instruct", "adapter": "LoRA r=%s" % cfg["lora_rank"],
                     "task": "rag-qa", "lora_run_id": run_id}.items():
            client.set_model_version_tag(MODEL_NAME, mv.version, k, v)
        print(f"registered {MODEL_NAME} version {mv.version} (alias '{a.alias}') from run {run.info.run_id}")


if __name__ == "__main__":
    main()
