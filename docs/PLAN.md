# Project 5 – Containerization of LLM: Plan

Assignment: "Containerization of LLM" (Tasks 1–7 + architecture diagram).
Knowledge document: *The Punjab Protection of Ownership of Immovable Property Act 2025* (10 pages).

## Machine check (2026-12-20)

| Item | Value |
|---|---|
| OS | Windows 10 Pro 19045, PowerShell 5.1 |
| CPU / RAM | Intel i7-7700HQ (4 cores / 8 threads, AVX2, no AVX-512), 8 GB RAM (~1.7 GB free at start) |
| Disk | C: 5.7 GB free (nothing of this project goes there), D: 43.7 GB free |
| Docker | Docker Desktop 29.10.1, WSL2 data on `D:\DockerData`, WSL limit 6 GB + 4 GB swap (`D:\DockerData\swap.vhdx`) |
| Kubernetes | minikube v1.39.0, kubectl (Docker Desktop); global `MINIKUBE_HOME=D:\mlproject\minikube` belongs to the old `mlops` profile |
| Python | 3.10.11 (project venv `.venv` on D:) |
| Already running | `rc-frontend`, `rc-backend`, `rc-pricing` (other project, auto-restart) – left untouched |

## Architecture (from the assignment diagram)

```
Training Dataset -> LoRA Fine-Tuning -> MLflow Tracking -> MLflow Model Registry
                                                              |
Streamlit GUI --query--> MLflow Model Serving -> Qwen 1.5B -> Answer + PDF citations / Refusal
     |
Sentence Transformer (all-MiniLM-L6-v2) -> ChromaDB
Docker Compose runs the app services;  Prometheus -> Grafana monitor them
```

## Components and where they live

| Box in diagram | Implementation | Folder |
|---|---|---|
| Training Dataset | Q&A pairs written from realestate.pdf (section + page) | `data/train/` |
| LoRA Fine-Tuning | PEFT LoRA on Qwen2.5-1.5B-Instruct, CPU, few steps | `mlflow/train_lora.py` |
| MLflow Tracking | experiments: `p5-lora-finetune`, `p5-rag-evaluation` | `mlflow/` |
| MLflow Model Registry | pyfunc model `p5-qwen-realestate` (Qwen + LoRA adapter), alias `production` | `mlflow/register_model.py` |
| MLflow Model Serving | MLflow scoring server (`/invocations`, `/ping`) + Prometheus metrics | `mlflow/serve.py`, `docker/Dockerfile.serving` |
| Qwen 1.5B | `Qwen/Qwen2.5-1.5B-Instruct` (Hugging Face, no login) | HF cache on D: |
| Streamlit GUI | chat UI, citations, refusal | `app/` |
| Sentence Transformer | `sentence-transformers/all-MiniLM-L6-v2` | `app/rag/` |
| ChromaDB | `chromadb/chroma` server container, collection `p5_realestate` | compose / k8s |
| Docker Compose | `docker-compose.yml` (prefix `p5-`, ports on 127.0.0.1 only) | repo root |
| Jenkins | declarative `jenkins/Jenkinsfile`: Checkout (GitHub) → Build → Tests → Push (local registry) → Deploy (K8s) | `jenkins/` |
| Minikube | own profile `p5`, own `MINIKUBE_HOME` and kubeconfig on D: | `k8s/` |
| Prometheus / Grafana | scrape app + serving metrics, provisioned dashboard | `monitoring/` |

## Steps

1. Read inputs, check machine, this plan.
2. Task 1 – repo + folder structure, git init, remote = github.com/umer227/LLM-Deployment.
3. Task 2 – PDF ingest (page-aware, section-aware chunks) → embeddings → ChromaDB; Streamlit app; Qwen answers via serving API; refusal rule (retrieval score threshold + model instructed to refuse).
4. Task 3 – training dataset, LoRA fine-tune (logged), RAG evaluation runs (logged), register pyfunc model, serve it with MLflow.
5. Task 4 – Dockerfiles (streamlit, mlflow, serving), compose with all services, verify end to end.
6. Task 5 – Jenkins in Docker (`p5-jenkins`), job from GitHub, run for real.
7. Task 6 – Minikube profile `p5`, manifests, deploy, expose Streamlit (NodePort + port-forward).
8. Task 7 – Prometheus + Grafana (compose + k8s), dashboard from files.
9. Report (DOCX + PDF), README, Postman collection, DEMO_SCRIPT, MORNING_SUMMARY, push.

## Memory budget

Qwen 1.5B is the dominant cost. Only one copy of the model runs at a time (either in Docker Compose
or in Minikube); the other stack is stopped while the other is demonstrated.
