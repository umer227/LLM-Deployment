# Demo script – Project 5: Containerization of LLM (about 10 minutes)

Run every command in **Windows PowerShell** from `D:\Mlops project 5`. Before the demo, start the stack you
want to show (Compose **or** Kubernetes; both at once do not fit into 8 GB RAM) and open the browser tabs.
The first answer after a start takes up to ~2 minutes because the model server loads the model.

---

## 0. Opening (30 s)

> "My project is a RAG assistant for the Punjab Protection of Ownership of Immovable Property Act 2025.
> It answers only from the PDF, cites section and page, and refuses everything else. The LLM is Qwen 1.5B
> with a LoRA adapter I fine-tuned myself. MLflow tracks, registers and serves the model, everything runs in
> Docker, Jenkins builds and deploys it to Kubernetes, and Prometheus and Grafana monitor it."

Show the architecture diagram (first page of `docs/report/MLOps_Project_5_LLM_Deployment.pdf`).

## 1. Repository – Task 1 (1 min)

```powershell
git remote -v
Get-ChildItem -Directory
```

> "The GitHub repo LLM-Deployment has the required folders: app, mlflow, docker, jenkins, k8s and monitoring,
> plus tests, data and docs. Model weights, caches and secrets are excluded by .gitignore."

## 2. Start the stack – Task 4 (1 min)

```powershell
docker compose up -d
docker compose ps
```

> "Six containers, all named p5-: Streamlit, MLflow, MLflow model serving, ChromaDB, Prometheus and Grafana.
> Each has health checks and memory/CPU limits, and every port is bound to 127.0.0.1 only."

## 3. The app – Task 2 (2 min)

Open http://127.0.0.1:8501 and ask:

1. `What is the punishment for illegal possession of immovable property?`
   > "The question is embedded with the Sentence Transformer, ChromaDB returns the closest sections, and
   > Qwen answers with the citation Section 4, page 3. In the expander you see the retrieved passages and
   > their similarity."
2. `Who won the cricket world cup in 2011?`
   > "The best similarity is far below the 0.30 threshold, so the app refuses without calling the model.
   > If a question is on-topic but not answered by the passages, the model itself refuses."

## 4. MLflow – Task 3 (2 min)

Open http://127.0.0.1:5050:

* Experiment **p5-lora-finetune** → run `lora-r8-steps24` → Model metrics.
  > "LoRA fine-tuning on CPU: 0.07 % trainable parameters, validation loss went from 0.71 to 0.52."
* Experiment **p5-rag-evaluation**.
  > "27 runs comparing chunk size, top-k and threshold, plus an answer-quality run through the served model:
  > refusal accuracy 1.0 and citation accuracy 0.87."
* **Models** → `p5-qwen-realestate` → version 2 with alias `@production`.
  > "The registered model is Qwen plus the LoRA adapter; the serving container loads the production alias."

Call the served model directly:

```powershell
$body = '{"dataframe_records":[{"question":"Where does the Act extend?","context":"[Section 1, page 2] (2) It extends to whole of the Punjab."}]}'
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:5001/invocations -ContentType application/json -Body $body
```

> "This is MLflow's scoring server with the /invocations endpoint. A Postman collection is in docs/."

## 5. Monitoring – Task 7 (1 min)

* http://127.0.0.1:9095/targets – "All targets are up: model serving, Streamlit and MLflow."
* http://127.0.0.1:3005 – "The Grafana dashboard is provisioned from files: model loaded, requests per
  status, latency p50/p95, tokens per second, memory and the app's answered/refused questions."

## 6. CI/CD and Kubernetes – Tasks 5 and 6 (2-3 min)

Stop Compose and start the cluster + Jenkins (takes a few minutes, do it before the demo if possible):

```powershell
docker compose stop
. .\scripts\env.ps1
minikube start -p p5
docker start p5-jenkins
```

Open http://127.0.0.1:8095/job/p5-llm-deployment/ :

> "The declarative Jenkinsfile checks out the code from GitHub, builds the three images in the Minikube Docker
> daemon, runs the pytest suite, pushes the images to the local registry, deploys with kubectl apply -k and
> waits for the rollouts, then runs a smoke test against Streamlit, MLflow and the model."

```powershell
kubectl -n p5-llm get deployments,pods,services
kubectl -n p5-llm get configmap p5-config -o yaml
minikube service p5-streamlit -n p5-llm -p p5 --url
# if that hangs or the page keeps reconnecting, use the forwarder from the README (then http://127.0.0.1:18501):
# docker run -d --rm --name p5-k8s-proxy --network p5 -p 127.0.0.1:18501:18501 -v "D:/Mlops project 5/docs/tools:/t:ro" python:3.12-slim python /t/tcp_proxy.py 18501 192.168.58.2 30851
```

> "Each component has a Deployment and a Service; configuration is in a ConfigMap and the Grafana password
> in a Secret. Streamlit is exposed as a NodePort and opened in the browser through minikube service."

## 7. Closing (30 s)

> "Main challenges were the 8 GB CPU-only laptop: I memory-mapped the model and computed in fp32 to make LoRA
> training possible, and served the model as 4-bit GGUF with llama.cpp. All problems and fixes are in the
> report."

## After the demo

```powershell
docker compose stop
minikube stop -p p5
docker stop p5-jenkins
```
