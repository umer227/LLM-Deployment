"""Tiny but real LoRA fine-tune of Qwen2.5-1.5B-Instruct on CPU, logged to MLflow.

Training data: data/train/qa_pairs.jsonl (questions written from the Act, answers with
[Section N, page P] citations, plus off-topic questions whose target is the refusal sentence).
Each example is formatted exactly like inference: system prompt + retrieved context + question.
Only the answer tokens are trained (prompt tokens masked with -100).

python mlflow/train_lora.py --steps 30 --max-len 448
"""
from __future__ import annotations

import argparse
import json
import os
import random
import sys
import time
from pathlib import Path

import mlflow
import psutil
import torch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))
sys.path.insert(0, str(ROOT / "mlflow"))
from p5_model.qwen_pyfunc import REFUSAL, build_messages  # noqa: E402
from rag import pdf_loader, prompting, store  # noqa: E402

DEFAULT_BASE = str(ROOT / ".cache" / "models" / "Qwen2.5-1.5B-Instruct")


def build_examples(pairs, top_k=2, ctx_chars=900):
    """Attach retrieved context (same retriever as the app) to every Q&A pair."""
    chunks = [c.to_dict() for c in pdf_loader.load_chunks(ROOT / "data" / "realestate.pdf")]
    os.environ.setdefault("CHROMA_PATH", str(ROOT / ".cache" / "chroma-train"))
    store.build_index(chunks)
    out = []
    for p in pairs:
        hits = store.search(p["question"], k=top_k)
        if p["answer"] != "REFUSAL" and p["section"]:
            # make sure the gold section is in the context (retrieval may rank it 2nd/3rd)
            if not any(h["section"] == p["section"] for h in hits):
                gold = next((dict(c, score=1.0) for c in chunks
                             if c["section"] == p["section"] and c["page"] == p["page"]), None)
                if gold:
                    hits = [gold] + hits[:top_k - 1]
        context = prompting.format_context(hits, max_chars=ctx_chars)
        target = REFUSAL if p["answer"] == "REFUSAL" else p["answer"]
        out.append({"question": p["question"], "context": context, "answer": target,
                    "refusal": p["answer"] == "REFUSAL"})
    return out


def load_base_mmap(path: str):
    """Qwen bf16 with the frozen base weights memory-mapped from model.safetensors (zero copy).

    The weights become file-backed pages: on an 8 GB laptop Windows can drop and re-read them from
    the file instead of writing 3 GB of private memory to the pagefile. Only LoRA weights, their
    gradients/optimizer state and activations are private memory."""
    import mmap
    import struct

    from transformers import AutoConfig, AutoModelForCausalLM
    f = open(Path(path) / "model.safetensors", "rb")
    mm = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
    n = struct.unpack("<Q", mm[:8])[0]
    header = json.loads(mm[8:8 + n])
    dtypes = {"BF16": torch.bfloat16, "F16": torch.float16, "F32": torch.float32}
    state = {}
    for name, info in header.items():
        if name == "__metadata__":
            continue
        a, b = info["data_offsets"]
        buf = memoryview(mm)[8 + n + a: 8 + n + b]
        state[name] = torch.frombuffer(buf, dtype=dtypes[info["dtype"]]).view(info["shape"])
    cfg = AutoConfig.from_pretrained(path)
    with torch.device("meta"):
        model = AutoModelForCausalLM.from_config(cfg, torch_dtype=torch.bfloat16)
    missing, unexpected = model.load_state_dict(state, strict=False, assign=True)
    model.tie_weights()                                   # lm_head shares the embedding matrix
    still_meta = [k for k, v in model.named_parameters() if v.is_meta]
    assert not still_meta and not unexpected, (still_meta, unexpected)
    model._p5_mmap = (f, mm)                              # keep the mapping alive
    # rotary inv_freq buffers are not in the checkpoint: rebuild them on CPU
    for mod in model.modules():
        if hasattr(mod, "inv_freq") and getattr(mod, "inv_freq").is_meta:
            inv, _ = mod.rope_init_fn(mod.config, torch.device("cpu"), **getattr(mod, "rope_kwargs", {}))
            mod.register_buffer("inv_freq", inv, persistent=False)
            mod.original_inv_freq = inv
    return model


def fp32_compute(model, vocab_chunks: int = 8):
    """Run every frozen bf16 Linear in fp32 (weights upcast per call, MKL sgemm on all cores).

    This CPU (AVX2, no AVX-512-BF16) runs bf16 matmuls through a slow, practically single-threaded
    fallback (~2 min per forward pass). Upcasting one weight matrix at a time keeps the bf16 weights
    memory-mapped and is ~10x faster. The tied lm_head (151936 x 1536) is computed in vocab chunks so
    the temporary fp32 copy stays ~120 MB."""
    import types

    import torch.nn.functional as F
    from torch import nn

    def linear_fp32(self, x):
        b = None if self.bias is None else self.bias.float()
        return F.linear(x.float(), self.weight.float(), b).to(x.dtype)

    def lm_head_fp32(self, x):
        xf = x.float()
        parts = [F.linear(xf, w.float()) for w in self.weight.chunk(vocab_chunks, dim=0)]
        return torch.cat(parts, dim=-1)                  # fp32 logits -> stable loss

    for name, mod in model.named_modules():
        if isinstance(mod, nn.Linear):
            mod.forward = types.MethodType(lm_head_fp32 if name.endswith("lm_head") else linear_fp32, mod)
    return model


def encode(tok, ex, max_len):
    prompt = tok.apply_chat_template(build_messages(ex["question"], ex["context"]), tokenize=False,
                                     add_generation_prompt=True)
    p_ids = tok(prompt, add_special_tokens=False)["input_ids"]
    a_ids = tok(ex["answer"] + tok.eos_token, add_special_tokens=False)["input_ids"]
    p_ids = p_ids[-(max_len - len(a_ids)):]          # keep the end of the prompt (question) if too long
    ids = p_ids + a_ids
    labels = [-100] * len(p_ids) + a_ids
    return torch.tensor([ids]), torch.tensor([labels])


@torch.no_grad()
def eval_loss(model, batches):
    model.eval()
    losses = [model(input_ids=i, labels=l).loss.item() for i, l in batches]
    model.train()
    return sum(losses) / max(1, len(losses))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default=os.getenv("BASE_MODEL", DEFAULT_BASE))
    ap.add_argument("--steps", type=int, default=30)
    ap.add_argument("--lr", type=float, default=2e-4)
    ap.add_argument("--rank", type=int, default=8)
    ap.add_argument("--alpha", type=int, default=16)
    ap.add_argument("--max-len", type=int, default=448)
    ap.add_argument("--val-size", type=int, default=6)
    ap.add_argument("--targets", default="q_proj,v_proj")
    ap.add_argument("--out", default=str(ROOT / "outputs" / "lora_adapter"))
    ap.add_argument("--experiment", default="p5-lora-finetune")
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args()

    from peft import LoraConfig, get_peft_model
    import warnings
    from transformers import AutoTokenizer
    warnings.filterwarnings("ignore", message="The given buffer is not writable")

    random.seed(a.seed)
    torch.manual_seed(a.seed)
    torch.set_num_threads(4)
    proc = psutil.Process()

    pairs = [json.loads(line) for line in open(ROOT / "data/train/qa_pairs.jsonl", encoding="utf-8")]
    examples = build_examples(pairs)
    random.shuffle(examples)
    val, train = examples[:a.val_size], examples[a.val_size:]
    ds_file = ROOT / "outputs" / "train_dataset_with_context.jsonl"
    ds_file.parent.mkdir(parents=True, exist_ok=True)
    ds_file.write_text("\n".join(json.dumps(e, ensure_ascii=False) for e in examples), encoding="utf-8")

    mlflow.set_experiment(a.experiment)
    with mlflow.start_run(run_name=f"lora-r{a.rank}-steps{a.steps}") as run:
        t_load = time.perf_counter()
        tok = AutoTokenizer.from_pretrained(a.base)
        model = fp32_compute(load_base_mmap(a.base))
        model.gradient_checkpointing_enable()
        model.enable_input_require_grads()
        cfg = LoraConfig(r=a.rank, lora_alpha=a.alpha, lora_dropout=0.05, bias="none",
                         target_modules=a.targets.split(","), task_type="CAUSAL_LM")
        model = get_peft_model(model, cfg)
        trainable, total = model.get_nb_trainable_parameters()
        load_s = time.perf_counter() - t_load

        train_b = [encode(tok, e, a.max_len) for e in train]
        val_b = [encode(tok, e, a.max_len) for e in val]
        mlflow.log_params({
            "base_model": "Qwen/Qwen2.5-1.5B-Instruct", "weights": "bf16 (memory-mapped)",
            "compute": "fp32 matmul (MKL)", "device": "cpu (4 threads)",
            "lora_rank": a.rank, "lora_alpha": a.alpha, "lora_dropout": 0.05, "target_modules": a.targets,
            "steps": a.steps, "batch_size": 1, "learning_rate": a.lr, "max_len": a.max_len,
            "train_examples": len(train_b), "val_examples": len(val_b),
            "refusal_examples": sum(e["refusal"] for e in examples),
            "trainable_params": trainable, "total_params": total})
        mlflow.log_metric("trainable_pct", 100 * trainable / total)
        mlflow.log_metric("model_load_s", load_s)
        mlflow.log_artifact(str(ROOT / "data/train/qa_pairs.jsonl"), "dataset")
        mlflow.log_artifact(str(ds_file), "dataset")
        print(f"trainable {trainable:,} / {total:,} params; train={len(train_b)} val={len(val_b)}", flush=True)

        v0 = eval_loss(model, val_b)
        mlflow.log_metric("val_loss", v0, step=0)
        print(f"val_loss before: {v0:.4f}", flush=True)

        opt = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=a.lr)
        sched = torch.optim.lr_scheduler.LambdaLR(opt, lambda s: min(1.0, (s + 1) / 3))
        model.train()
        t_train = time.perf_counter()
        for step in range(1, a.steps + 1):
            ids, labels = train_b[(step - 1) % len(train_b)]
            t0 = time.perf_counter()
            loss = model(input_ids=ids, labels=labels).loss
            loss.backward()
            torch.nn.utils.clip_grad_norm_([p for p in model.parameters() if p.requires_grad], 1.0)
            opt.step()
            sched.step()
            opt.zero_grad()
            dt = time.perf_counter() - t0
            rss = proc.memory_info().rss / 2**30
            mlflow.log_metrics({"train_loss": loss.item(), "step_time_s": dt, "rss_gb": rss}, step=step)
            print(f"step {step:3}/{a.steps} loss {loss.item():.4f} tokens {ids.shape[1]} {dt:.1f}s rss {rss:.2f} GB",
                  flush=True)
        train_s = time.perf_counter() - t_train

        v1 = eval_loss(model, val_b)
        mlflow.log_metric("val_loss", v1, step=a.steps)
        mlflow.log_metrics({"val_loss_before": v0, "val_loss_after": v1, "train_time_s": train_s,
                            "peak_rss_gb": proc.memory_info().peak_wset / 2**30
                            if hasattr(proc.memory_info(), "peak_wset") else rss})
        print(f"val_loss after: {v1:.4f}  (before {v0:.4f}); train time {train_s/60:.1f} min", flush=True)

        model.save_pretrained(a.out)
        tok.save_pretrained(a.out)
        mlflow.log_artifacts(a.out, "lora_adapter")
        mlflow.set_tags({"stage": "fine-tuning", "adapter_path": a.out})
        print("run_id", run.info.run_id)
        (ROOT / "outputs" / "last_lora_run.txt").write_text(run.info.run_id)


if __name__ == "__main__":
    main()
