# LLM-Deployment – Containerization of an LLM (MLOps Project 5)

A RAG chatbot that answers questions **only** from *The Punjab Protection of Ownership of Immovable
Property Act 2025* (`data/realestate.pdf`). Every answer cites the **section and page**; questions the
Act does not answer are **politely refused**. The model is **Qwen2.5-1.5B-Instruct** (Hugging Face,
open source) with a **LoRA adapter** fine-tuned on Q&A pairs from the Act. It is tracked, registered
and served with **MLflow**, packaged with **Docker / Docker Compose**, built and deployed by **Jenkins**
to **Minikube**, and monitored with **Prometheus + Grafana**.

Student: M. Umer (SAP 70154603), The University of Lahore – MLOps.

## Architecture

```
            MLOps lifecycle                                         Monitoring
 Training dataset (data/train/qa_pairs.jsonl)                Prometheus  --->  Grafana
        |                                                        ^  scrapes /metrics
 LoRA fine-tuning (PEFT, CPU)  -> MLflow Tracking                |
        |                                                        |
 MLflow Model Registry: p5-qwen-realestate@production            |
        |                                                        |
 MLflow Model Serving (scoring server, /invocations) ------------+
        |
 Qwen 1.5B (GGUF Q4_K_M + LoRA, llama.cpp)  -> Answer + PDF citations / Refusal
        ^
        | question + retrieved context
 Streamlit GUI -> Sentence Transformer (all-MiniLM-L6-v2) -> ChromaDB (p5_realestate)

 Docker Compose (p5-*) runs all services; Jenkins builds -> tests -> pushes -> deploys to Minikube p5
```

| Folder | Content |
|---|---|
| `app/` | Streamlit GUI (`streamlit_app.py`), RAG code (`rag/`: PDF chunking with section + page, MiniLM embeddings, ChromaDB, refusal rule, citations, model-serving client, Prometheus metrics), `ingest.py` |
| `mlflow/` | `train_lora.py` (LoRA fine-tune), `evaluate_rag.py` (retrieval + answer-quality experiments), `register_model.py` (pyfunc model → registry), `serve.py` (MLflow scoring server + `/metrics`), `p5_model/` (pyfunc code), `benchmark_inference.py` |
| `docker/` | `Dockerfile.streamlit`, `Dockerfile.mlflow`, `Dockerfile.serving` |
| `docker-compose.yml` | all services: Streamlit, MLflow, model serving, ChromaDB, Prometheus, Grafana |
| `jenkins/` | declarative `Jenkinsfile`, Jenkins image, plugins, job bootstrap |
| `k8s/` | Kustomize: namespace, ConfigMap, Deployments + Services (Streamlit, MLflow, model serving, ChromaDB, Prometheus, Grafana), Secret template |
| `monitoring/` | Prometheus config + alert rules, Grafana provisioning + dashboard |
| `data/` | the Act PDF, training Q&A pairs, evaluation questions |
| `tests/` | pytest: chunking, citations, refusal, payloads, Compose/K8s/monitoring files |
| `scripts/` | helper scripts (env, Minikube, seeding, Jenkins) |
| `docs/` | report (PDF + DOCX), plan, decisions, demo script, Postman collection |

## Requirements

Windows 10/11 with Docker Desktop (WSL2), minikube ≥ 1.34, kubectl, Python 3.10, ~8 GB RAM.
Model files are **not** in git. Download them once (≈1.2 GB, no Hugging Face login needed):

```powershell
python -m venv .venv
.\.venv\Scripts\pip install huggingface_hub==0.26.5
.\.venv\Scripts\python -c "from huggingface_hub import hf_hub_download as d; d('Qwen/Qwen2.5-1.5B-Instruct-GGUF','qwen2.5-1.5b-instruct-q4_k_m.gguf', local_dir='.cache/models/Qwen2.5-1.5B-Instruct-GGUF')"
```

For fine-tuning also download `Qwen/Qwen2.5-1.5B-Instruct` (3.1 GB) to `.cache/models/Qwen2.5-1.5B-Instruct`
and install `pip install -r requirements-dev.txt` (torch CPU, transformers, peft, mlflow, chromadb, ...).

## 1. Fine-tune, track and register (MLflow)

```powershell
$env:MLFLOW_TRACKING_URI = "http://127.0.0.1:5050"          # MLflow of docker compose (or a local mlflow server)
.\.venv\Scripts\python mlflow\train_lora.py --steps 24 --max-len 384     # LoRA, logged to p5-lora-finetune
.\.venv\Scripts\python mlflow\register_model.py                          # -> p5-qwen-realestate@production
.\.venv\Scripts\python mlflow\evaluate_rag.py --sweep                    # retrieval experiments
.\.venv\Scripts\python mlflow\evaluate_rag.py --answers                  # answer quality via model serving
```

## 2. Run everything with Docker Compose

```powershell
docker compose up -d --build
docker compose ps
```

| Service | URL (localhost only) |
|---|---|
| Streamlit chatbot | http://127.0.0.1:8501 |
| MLflow UI (tracking + registry) | http://127.0.0.1:5050 |
| MLflow model serving | http://127.0.0.1:5001 (`POST /invocations`, `GET /ping`, `GET /metrics`) |
| ChromaDB | http://127.0.0.1:8001 |
| Prometheus | http://127.0.0.1:9095 |
| Grafana | http://127.0.0.1:3005 (anonymous viewer; admin / admin) |

Test the model API (or import `docs/p5-model-serving.postman_collection.json` into Postman):

```powershell
$body = '{"dataframe_records":[{"question":"Where does the Act extend?","context":"[Section 1, page 2] (2) It extends to whole of the Punjab."}]}'
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:5001/invocations -ContentType application/json -Body $body
```

## 3. Kubernetes (Minikube profile p5) and Jenkins

```powershell
. .\scripts\env.ps1                                                   # own MINIKUBE_HOME + KUBECONFIG on D:
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\k8s-up.ps1    # cluster p5 + registry addon
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\k8s-seed.ps1  # model GGUF + MLflow data -> node
kubectl create namespace p5-llm
kubectl -n p5-llm create secret generic p5-secrets --from-literal=GRAFANA_ADMIN_PASSWORD=admin   # never committed
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\jenkins.ps1   # Jenkins on http://127.0.0.1:8095
```

Run the job **p5-llm-deployment** (Build with Parameters). Stages: Checkout (GitHub) → Build images
(in the Minikube Docker daemon) → Tests (pytest) → Push to the local registry (`localhost:5000`, minikube
registry addon) → Deploy to Kubernetes (`kubectl apply -k k8s`, new image tags, rollout) → Smoke test.

Manual deploy without Jenkins (model serving starts at 0 replicas and is scaled up once ChromaDB,
MLflow and Streamlit are ready, because starting everything at once overloads an 8 GB laptop):

```powershell
kubectl apply -k k8s
kubectl -n p5-llm rollout status deployment/p5-streamlit --timeout=900s
kubectl -n p5-llm scale deployment/p5-model-serving --replicas=1
kubectl -n p5-llm get pods,svc
minikube service p5-streamlit -n p5-llm -p p5 --url       # Streamlit in the browser
```

If `minikube service` / `kubectl port-forward` drop the Streamlit websocket on a busy machine, forward the
NodePort with a small container on the minikube network instead (see `docs/tools/tcp_proxy.py`):

```powershell
docker run -d --rm --name p5-k8s-proxy --network p5 -p 127.0.0.1:18501:18501 -v "D:/Mlops project 5/docs/tools:/t:ro" python:3.12-slim python /t/tcp_proxy.py 18501 192.168.58.2 30851
```

## Monitoring

Prometheus scrapes the model server (`p5_serving_requests_total`, `p5_serving_request_latency_seconds`,
`p5_serving_generated_tokens_total`, `p5_serving_model_loaded`, process memory), the Streamlit app
(`p5_app_queries_total{outcome}`, answer latency, retrieval score, `p5_app_dependency_up`) and MLflow.
Grafana loads the dashboard **"P5 · LLM RAG – Model Serving & App Health"** from `monitoring/grafana/`.

## Results (measured on the 8 GB, CPU-only laptop)

| What | Result |
|---|---|
| LoRA fine-tune (r=8, q/v proj, 24 steps, CPU) | validation loss 0.7125 → 0.5235, 13.4 min, 0.07 % trainable parameters |
| Retrieval sweep (27 MLflow runs) | 600/900-char chunks: section hit rate 0.867, refusal accuracy 0.95 |
| Answer quality through MLflow serving (20 questions) | refusal accuracy 1.0, citation accuracy 0.867, keyword accuracy 0.80, mean latency 14.9 s |
| Serving | GGUF Q4_K_M + LoRA on llama.cpp: ~1.3 GB RAM, 5–10 tokens/s |

## Resource notes (8 GB laptop)

* Serving uses the official **GGUF Q4_K_M** of Qwen2.5-1.5B-Instruct on llama.cpp (~1.3 GB RAM, 5–10 tokens/s
  on 4 CPU cores). The bf16 PyTorch model (3.1 GB) is used only for LoRA training.
* Run either the Compose stack or the Minikube stack, not both at once.

See `docs/DECISIONS.md` for all design decisions and `docs/report/` for the full report with screenshots.
