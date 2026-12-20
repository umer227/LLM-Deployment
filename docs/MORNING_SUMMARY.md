# Morning summary – Project 5 (Containerization of LLM)

Everything was done overnight on 20-12-2026 without questions; open decisions are in `docs/DECISIONS.md`.

## Deliverables

| What | Where |
|---|---|
| Report (PDF + DOCX, template style, real screenshots) | `docs/report/MLOps_Project_5_LLM_Deployment.pdf` / `.docx` |
| GitHub repository (public, pushed) | https://github.com/umer227/LLM-Deployment |
| README | `README.md` |
| Demo script (commands + what to say) | `docs/DEMO_SCRIPT.md` |
| Postman collection for the model-serving API | `docs/p5-model-serving.postman_collection.json` |
| Plan / decisions | `docs/PLAN.md`, `docs/DECISIONS.md` |
| Screenshots (raw PNGs) | `docs/screenshots/` |

## What was done and verified

| Task | Status | Evidence |
|---|---|---|
| 1 GitHub repo + folders | done, pushed | repo link above; Figures 1-4 |
| 2 Streamlit + Sentence Transformer + ChromaDB + Qwen 1.5B | done, verified in the browser (answer with citations and a refusal) | Streamlit figures; 36 pytest tests pass |
| 3 MLflow tracking / registry / serving | done: real CPU LoRA run (val loss 0.7125 → 0.5235, 13.4 min), 27-run retrieval sweep, answers eval through serving (refusal acc. 1.0, citation acc. 0.867, keyword acc. 0.80, mean 14.9 s); model `p5-qwen-realestate` v2 @production served | MLflow UI figures, serving API figure |
| 4 Dockerfiles + docker-compose.yml | done, all 6 containers healthy | Compose figures |
| 5 Jenkins (declarative, Checkout → Build → Tests → Push local registry → Deploy K8s → Smoke test) | done, **ran for real**: build #1 and #2 failed (deploy timeout / Docker Hub timeout, fixed), **build #3 SUCCESS** in all stages | stage view + console figures |
| 6 K8s on Minikube p5 | done: Deployments + Services for Streamlit, MLflow, model serving, ChromaDB, Prometheus, Grafana; ConfigMaps + Secret; all 6 pods 1/1; Streamlit in the cluster answered in the browser | `kubectl get` + browser figures |
| 7 Prometheus + Grafana | done (Compose and K8s manifests); dashboard provisioned from files, real data | Prometheus targets + Grafana figures |
| Report | `docs/report/` PDF (30 pages, 29 figures) + DOCX | – |

## URLs, ports and logins (all bound to 127.0.0.1)

| Service | Docker Compose | Kubernetes (Minikube p5, namespace p5-llm) | Login |
|---|---|---|---|
| Streamlit app | http://127.0.0.1:8501 | NodePort 30851 → `minikube service p5-streamlit -n p5-llm -p p5 --url` | none |
| MLflow UI (tracking + registry) | http://127.0.0.1:5050 | NodePort 30500 (`minikube service p5-mlflow ...`) | none |
| MLflow model serving | http://127.0.0.1:5001 (`/invocations`, `/ping`, `/health`, `/metrics`) | NodePort 30501 | none |
| ChromaDB | http://127.0.0.1:8001 | ClusterIP only | none |
| Prometheus | http://127.0.0.1:9095 | NodePort 30909 | none |
| Grafana | http://127.0.0.1:3005 | NodePort 30300 | anonymous Viewer; admin user **admin / admin** (Grafana's documented default; Compose: `GRAFANA_ADMIN_PASSWORD`, K8s: Secret `p5-secrets`) |
| Jenkins | http://127.0.0.1:8095/job/p5-llm-deployment/ | – | **no login** (setup wizard disabled; local demo only) |

On Windows with the Docker driver the node IP (192.168.58.2) is not reachable from the browser; use
`minikube service ... --url` (keep that window open), `kubectl port-forward`, or the `tcp_proxy.py` container
from the README (most reliable on this laptop).

## State left running / stopped

* **Docker Compose stack (`p5-llm`)**: stopped (`docker compose stop`), containers and volumes kept.
  Start: `docker compose up -d` (model serving needs ~2 min to load the model).
* **Minikube profile p5**: stopped (`minikube stop -p p5` with `. .\scripts\env.ps1`). Start:
  `. .\scripts\env.ps1; minikube start -p p5`. All pods start together after a restart; if the laptop
  struggles, run `kubectl -n p5-llm scale deployment/p5-model-serving --replicas=0` and scale it back to 1 once
  the other pods are 1/1.
* **Jenkins (`p5-jenkins`)**: stopped (`docker stop p5-jenkins`). Start: `docker start p5-jenkins`, then
  http://127.0.0.1:8095 (after Minikube is running, because builds use the node's Docker daemon).
* Nothing of the other projects was started or stopped by me.
* Both the Compose stack and Minikube + Jenkins together do not fit in 8 GB with Oracle running: run one at a time.

## Created outside the project folder (all named p5 / p5-)

* `D:\p5-data\` – Minikube home of profile **p5** (`D:\p5-data\minikube`), its kubeconfig (`D:\p5-data\kube\config`)
  and the Jenkins copies of kubeconfig + Docker TLS certificates (`D:\p5-data\jenkins`, private keys: never commit).
* Docker containers: `p5-chromadb`, `p5-mlflow`, `p5-model-serving`, `p5-streamlit`, `p5-prometheus`, `p5-grafana`
  (Compose project `p5-llm`), `p5-jenkins`, `p5` (the Minikube node).
* Docker images: `p5-streamlit`, `p5-mlflow`, `p5-model-serving`, `p5-jenkins:local`; pulled `chromadb/chroma:0.5.23`,
  `prom/prometheus:v2.55.1`, `grafana/grafana:11.3.1`, `jenkins/jenkins:lts` (base of p5-jenkins), `docker:29-cli`
  stage images, `python:3.12-slim` (was already present).
* Docker volumes: `p5-chroma-data`, `p5-prometheus-data`, `p5-grafana-data`, `p5-jenkins-home`, `p5` (Minikube).
  Docker networks: `p5-net` (Compose), `p5` (Minikube).
* Inside the project folder but not in git: `.venv\` (Python 3.10), `.cache\` (Qwen bf16 3.1 GB, Qwen GGUF 1.1 GB,
  MiniLM, pip/HF caches, llama.cpp source), `mlflow-data\` (MLflow SQLite DB + artifacts), `outputs\` (LoRA adapter).
* Temporary helper files of the screenshot tool in `%TEMP%\capture_*` (small, safe to delete).
* `p5-k8s-proxy` (throw-away forwarder container, created and removed again).

## Things touched that existed before

* **Docker Desktop** was stopped (`docker desktop stop`) during LoRA training to free RAM and started again
  afterwards (`docker desktop start`). Nothing else of Docker was changed.
* **No** container, image, volume, cluster or folder of the other projects was stopped, modified or deleted.
  All of them (p1-*, p2-*, p4-*, mlops, mlops-jenkins, flask-container, minikube profiles mlops / p4-fraud)
  were already stopped when the session started and are still stopped. `minikube profile list` with the p5
  home lists `mlops` and `p4-fraud` as "invalid profiles" and suggests deleting them – **do not**, they belong
  to the other projects' Minikube homes.
* The containers `rc-frontend`, `rc-backend`, `rc-pricing` were running at the start and were stopped and
  removed at 02:17 by something outside this session (Docker events: kill/stop/destroy; their images
  `rc-*:1.0` are still there). I did not run any command on them and did not recreate them.
* Oracle database services were never touched.

## Start commands

```powershell
cd "D:\Mlops project 5"
# Docker Compose stack
docker compose up -d
# Kubernetes + Jenkins (stop Compose first: both together do not fit in 8 GB)
docker compose stop
. .\scripts\env.ps1
minikube start -p p5
docker start p5-jenkins
kubectl -n p5-llm get pods
minikube service p5-streamlit -n p5-llm -p p5 --url
```

## Notes / left for you

* **Check the report** (`docs/report/MLOps_Project_5_LLM_Deployment.docx`) and add anything your instructor
  expects (e.g. a signature); the date on the cover is 20-12-2026 as requested.
* **Git history note**: an early commit (`33c6e67`) that briefly contained `mlflow-data/` (MLflow SQLite DB and
  run artifacts, no secrets, no model weights) was pushed and then replaced by an amended commit with
  `--force-with-lease`. It is no longer on any branch, but GitHub may keep unreachable commits for a while.
* Docker Hub pulls from inside the Minikube node were slow/time-outs at night; if a fresh deploy waits for
  an image pull, simply rerun the Jenkins job.
* The browser shots of the cluster's Streamlit used `docs/tools/tcp_proxy.py` (container `p5-k8s-proxy`,
  already removed) because `minikube service --url` hung on this machine; the command is in the README.
* Optional: delete the Jenkins builds #1 and #2 if you do not want the failed runs shown (they are kept
  because the report explains them).
* The dev venv got `pymupdf` (only used to check the PDF pages).
