"""MLflow pyfunc model: Qwen2.5-1.5B-Instruct + LoRA adapter, answers questions from given context.

Backends (config "backend"):
  llama.cpp     (default, serving) Qwen2.5-1.5B-Instruct GGUF Q4_K_M + the LoRA adapter converted to GGUF
  transformers  bf16 Hugging Face weights + PEFT adapter merged (needs ~4 GB RAM; used for training/eval)

Input  (DataFrame / dataframe_records):  question, context [, max_new_tokens]
Output (list of dicts):                 answer, refused, generated_tokens, latency_s

The registered model holds the LoRA adapter (PEFT + GGUF), this code and a config (base model id +
revision, generation settings). The base weights are read from a mounted folder (BASE_GGUF_PATH /
BASE_MODEL_PATH), so the registry does not store another copy of them.
"""
from __future__ import annotations

import json
import os
import time

import mlflow.pyfunc

SYSTEM_PROMPT = (
    "You are a legal assistant for the Punjab Protection of Ownership of Immovable Property Act 2025. "
    "Answer ONLY with facts stated in the provided context. Keep the answer short (1-3 sentences) and "
    "end it with the citation in brackets, e.g. [Section 4, page 3]. "
    "If the context does not contain the answer, reply exactly: "
    "\"I'm sorry, I can only answer questions about the Punjab Protection of Ownership of Immovable "
    "Property Act 2025, and I could not find this in the document.\""
)
REFUSAL = ("I'm sorry, I can only answer questions about the Punjab Protection of Ownership of "
           "Immovable Property Act 2025, and I could not find this in the document.")


def build_messages(question: str, context: str) -> list[dict]:
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": f"Context:\n{context}\n\nQuestion: {question}"},
    ]


def artifact_path(context, key):
    """Artifact path from the MLflow context. A model logged on Windows stores relative artifact
    paths with backslashes ('artifacts\\config.json'); in the Linux container they must be '/'."""
    p = context.artifacts.get(key)
    if p and not os.path.exists(p) and "\\" in p:
        p = p.replace("\\", "/")
    return p


class QwenRagModel(mlflow.pyfunc.PythonModel):
    def load_context(self, context):
        with open(artifact_path(context, "config"), encoding="utf-8") as f:
            self.cfg = json.load(f)
        self.threads = int(os.getenv("MODEL_THREADS", self.cfg.get("threads", 4)))
        self.lora = os.getenv("P5_DISABLE_LORA") != "1"
        self._context, self.backend = context, None
        # P5_LAZY_LOAD=1 (set by register_model.py): mlflow.pyfunc.log_model calls load_context on the
        # host while saving; defer the LLM load to the first generation instead.
        if os.getenv("P5_LAZY_LOAD") != "1":
            self._load()

    def _load(self):
        context = self._context
        if self.cfg.get("backend", "llama.cpp") == "llama.cpp":
            self._load_llama_cpp(context)
        else:
            self._load_transformers(context)

    # --- llama.cpp: Qwen GGUF Q4_K_M (~1.1 GB) + LoRA adapter converted to GGUF ---------------------
    def _load_llama_cpp(self, context):
        from llama_cpp import Llama
        base = os.getenv("BASE_GGUF_PATH") or self.cfg["base_gguf"]
        adapter = artifact_path(context, "lora_gguf") if self.lora else None
        self.llm = Llama(model_path=base, lora_path=adapter, n_ctx=int(self.cfg.get("n_ctx", 2048)),
                         n_threads=self.threads, n_batch=256, use_mmap=True, verbose=False)
        self.backend = "llama.cpp"

    # --- transformers: bf16 HF weights + PEFT adapter merged (needs ~4 GB RAM) ----------------------
    def _load_transformers(self, context):
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer
        torch.set_num_threads(self.threads)
        base = os.getenv("BASE_MODEL_PATH") or self.cfg["base_model"]
        rev = None if os.path.isdir(base) else self.cfg.get("revision")
        self.tok = AutoTokenizer.from_pretrained(base, revision=rev)
        model = AutoModelForCausalLM.from_pretrained(base, revision=rev, torch_dtype=torch.bfloat16,
                                                     low_cpu_mem_usage=True)
        adapter = artifact_path(context, "lora_adapter")
        if self.lora and adapter and os.path.isdir(adapter):
            from peft import PeftModel
            model = PeftModel.from_pretrained(model, adapter).merge_and_unload()
        self.model = model.eval()
        self.backend = "transformers"

    def _generate(self, question, context, max_new_tokens):
        if self.backend is None:
            self._load()
        msgs = build_messages(question, context)
        t0 = time.perf_counter()
        if self.backend == "llama.cpp":
            r = self.llm.create_chat_completion(messages=msgs, max_tokens=max_new_tokens, temperature=0.0,
                                                repeat_penalty=1.05)
            answer = r["choices"][0]["message"]["content"].strip()
            n = int(r["usage"]["completion_tokens"])
        else:
            import torch
            text = self.tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True)
            ids = self.tok(text, return_tensors="pt")
            with torch.inference_mode():
                out = self.model.generate(**ids, max_new_tokens=max_new_tokens, do_sample=False,
                                          repetition_penalty=1.05, pad_token_id=self.tok.eos_token_id)
            new = out[0, ids["input_ids"].shape[1]:]
            answer, n = self.tok.decode(new, skip_special_tokens=True).strip(), int(new.shape[0])
        return answer, n, round(time.perf_counter() - t0, 2)

    def predict(self, context, model_input, params=None):
        rows = model_input.to_dict(orient="records") if hasattr(model_input, "to_dict") else list(model_input)
        default_max = int((params or {}).get("max_new_tokens", self.cfg.get("max_new_tokens", 96)))
        results = []
        for r in rows:
            q = str(r.get("question", "")).strip()
            ctx = str(r.get("context", "") or "").strip()
            mx = int(r.get("max_new_tokens") or default_max)
            if not q:
                results.append({"answer": "", "refused": True, "generated_tokens": 0, "latency_s": 0.0})
                continue
            if not ctx:
                results.append({"answer": REFUSAL, "refused": True, "generated_tokens": 0, "latency_s": 0.0})
                continue
            ans, n, dt = self._generate(q, ctx, mx)
            refused = "could not find this in the document" in ans.lower()
            results.append({"answer": ans, "refused": refused, "generated_tokens": n, "latency_s": dt})
        return results
