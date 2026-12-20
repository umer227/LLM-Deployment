"""Content of the Project 5 report. docs/tools/build_report.py turns this into DOCX + PDF.

Each section = Heading 1 (one task). Each step = Heading 2 with commands, screenshots
(files in docs/screenshots) and an explanation (including problems faced and how they were solved).
"""

REPO = "https://github.com/umer227/LLM-Deployment"

COVER = {
    "title": "MLOps Project 5: Containerization of LLM",
    "rows": [
        ("University", "The University of Lahore"),
        ("Subject", "MLOps (CS02125)"),
        ("Instructor", "M. Sikandar Hayat"),
        ("Student Name", "M. Umer"),
        ("SAP ID", "70154603"),
        ("GitHub Repository", REPO),
        ("Submission Date", "20-12-2026"),
    ],
}

INTRO = (
    "This project deploys a Retrieval-Augmented Generation (RAG) assistant for the Punjab Protection of "
    "Ownership of Immovable Property Act 2025 (realestate.pdf, 10 pages). A Streamlit GUI embeds the question "
    "with a Sentence Transformer (all-MiniLM-L6-v2), retrieves the most similar passages of the Act from "
    "ChromaDB and sends them to Qwen2.5-1.5B-Instruct, which is fine-tuned with LoRA, tracked and registered "
    "in MLflow and served with MLflow Model Serving. The answer always cites the section and page of the PDF; "
    "questions that the Act does not answer are refused politely. Everything runs in Docker containers "
    "(Docker Compose and Kubernetes on Minikube), is built and deployed by a Jenkins pipeline and is monitored "
    "with Prometheus and Grafana. Environment: Windows 10 Pro, Windows PowerShell, Docker Desktop 29 (WSL2), "
    "Intel i7-7700HQ (4 cores) with 8 GB RAM and no GPU, so all training and inference runs on the CPU. "
    "Command figures are screenshots of the actual PowerShell windows; web figures are screenshots of the "
    "real web UIs."
)

WORKFLOW = ("Training Dataset → LoRA Fine-Tuning → MLflow Tracking → MLflow Model Registry → MLflow Model "
            "Serving → Qwen 1.5B → Answer + PDF Citations / Refusal;   Streamlit GUI → Sentence Transformer → "
            "ChromaDB;   Docker Compose;   Prometheus → Grafana")

INTRO_FIGURES = [("arch_diagram.png", "Architecture and workflow of the project (every box of the assignment diagram)")]

INTRO_EXTRA = [
    "Request flow: (1) the user asks a question in Streamlit; (2) the question is embedded with "
    "all-MiniLM-L6-v2 and the 3 most similar chunks are read from ChromaDB; (3) if the best cosine similarity "
    "is below 0.30 the app refuses without calling the model; (4) otherwise the chunks (with section and page "
    "labels) and the question are sent to the MLflow scoring server (/invocations), which runs the registered "
    "model 'p5-qwen-realestate@production' (Qwen2.5-1.5B-Instruct + LoRA adapter); (5) the answer is shown with "
    "the citations, or the model's refusal sentence is shown when the passages do not contain the answer. "
    "Every container exposes health and Prometheus metrics, which Grafana visualises.",
]

SECTIONS = [
    # ------------------------------------------------------------------ Task 1
    {
        "title": "Task 1: GitHub Repository and Project Structure",
        "steps": [
            {
                "title": "Step 1.1: Tools used",
                "commands": [
                    "docker --version; docker compose version",
                    "minikube version; kubectl version --client",
                    "git --version; .\\.venv\\Scripts\\python.exe --version",
                    ".\\.venv\\Scripts\\python.exe -m pip list | Select-String 'torch|transformers|peft|mlflow|chromadb|streamlit|sentence'",
                ],
                "figures": [("fig01_tools.png", "Docker, Minikube, kubectl, Git, Python and the main ML libraries")],
                "explanation": (
                    "Docker (with Docker Compose) runs the containers, Minikube provides the local Kubernetes "
                    "cluster and kubectl manages it. A Python 3.10 virtual environment on drive D: holds the ML "
                    "libraries: PyTorch (CPU) and Transformers for Qwen, PEFT for LoRA, sentence-transformers "
                    "for embeddings, ChromaDB as vector database, MLflow for tracking/registry/serving and "
                    "Streamlit for the GUI. All model files, pip caches and Hugging Face caches were placed on "
                    "drive D: (HF_HOME, PIP_CACHE_DIR) because drive C: has little free space."
                ),
            },
            {
                "title": "Step 1.2: Repository LLM-Deployment and folder structure",
                "commands": [
                    "git remote -v",
                    "Get-ChildItem -Directory | Format-Wide Name -Column 5",
                    "Get-ChildItem app, mlflow, docker, jenkins, k8s, monitoring, tests, data -Recurse -File | Group-Object DirectoryName",
                ],
                "figures": [("fig02_structure.png", "Repository remote and the required folders app/, mlflow/, docker/, jenkins/, k8s/, monitoring/")],
                "explanation": (
                    "The public GitHub repository " + REPO + " contains exactly the folders requested in Task 1: "
                    "app/ (Streamlit GUI and the RAG package: PDF loader, ChromaDB store, prompt/citation logic, "
                    "model client, Prometheus metrics), mlflow/ (LoRA training, RAG evaluation, model "
                    "registration, the pyfunc model and the serving wrapper), docker/ (Dockerfiles), jenkins/ "
                    "(Jenkinsfile and the Jenkins image), k8s/ (Kubernetes manifests) and monitoring/ "
                    "(Prometheus and Grafana configuration). docs/, tests/, data/ and scripts/ hold the report, "
                    "unit tests, the PDF and datasets, and helper scripts. The .gitignore keeps secrets "
                    "(.env, kubeconfigs, keys), the virtual environment, caches, model weights (*.safetensors, "
                    "*.gguf) and the MLflow store out of git."
                ),
            },
            {
                "title": "Step 1.3: Code pushed to GitHub",
                "commands": ["git add -A", "git commit -m \"...\"", "git push -u origin main"],
                "figures": [("web_github_repo.png", "The public GitHub repository umer227/LLM-Deployment")],
                "explanation": (
                    "Before every commit the staged files were scanned for passwords, tokens and keys; none "
                    "were found (the only credentials are the documented local Grafana default, injected from "
                    "an environment variable in Compose and from a Kubernetes Secret created at deploy time). "
                    "Problem faced: in the first push a mistake while editing .gitignore removed the "
                    "'mlflow-data/' line, so the local MLflow store (SQLite file and small run files, no model "
                    "weights) was pushed. It was fixed immediately by restoring the ignore rule, removing the "
                    "folder from the index and amending the commit (force push of the only commit of the new "
                    "repository)."
                ),
            },
        ],
    },
    # ------------------------------------------------------------------ Task 2
    {
        "title": "Task 2: Streamlit GUI, Sentence Transformer, ChromaDB and Qwen 1.5B",
        "steps": [
            {
                "title": "Step 2.1: Knowledge base: section- and page-aware chunks of realestate.pdf",
                "commands": [
                    "$out = .\\.venv\\Scripts\\python.exe -W ignore app\\rag\\pdf_loader.py data\\realestate.pdf",
                    "$out[0..22]; '   ... (rows omitted) ...'; $out[-8..-1]",
                ],
                "figures": [("fig04_chunks.png", "41 chunks covering sections 1-27 on pages 1-10, each with section number, heading and page")],
                "explanation": (
                    "app/rag/pdf_loader.py reads the PDF page by page with pypdf, removes the page headers, "
                    "detects section starts (for example '4. Illegal possession.-') with a regular expression and "
                    "splits long sections into chunks of at most 900 characters with 120 characters overlap. "
                    "Every chunk keeps its section number, heading and page, which later become the citation. "
                    "Footnotes that quote the old (substituted or omitted) wording of the Act are not indexed, "
                    "because they are no longer law; sections that the amendment omitted are indexed as a short "
                    "note so the assistant can say that the section was omitted. Problems solved: the first "
                    "regular expression read '15.' as section 5, missed section 27 because the PDF uses the "
                    "Unicode minus sign (U+2212) as dash, and kept amendment markers such as '1[and saving ]' "
                    "in headings; all three were fixed and are covered by unit tests."
                ),
            },
            {
                "title": "Step 2.2: Embeddings and ChromaDB, prompt, citations and refusal",
                "commands": [".\\.venv\\Scripts\\python.exe -m pytest tests -v"],
                "figures": [("fig05_pytest.png", "36 unit tests: chunking, citations, refusal, payloads, deployment files")],
                "explanation": (
                    "app/rag/store.py embeds the chunks with the Sentence Transformer all-MiniLM-L6-v2 (384 "
                    "dimensions, 90 MB, fast on CPU) and stores them in the ChromaDB collection 'p5_realestate' "
                    "with cosine distance and the section/page metadata (HTTP client to the ChromaDB container, "
                    "or a local persistent client for tests). app/rag/prompting.py builds the context with "
                    "labels like '[Section 4 (Illegal possession), page 3]' and the citation list. Refusal has two "
                    "layers: (1) if the best similarity is below 0.30, the app refuses without calling the LLM "
                    "(cheap and safe for off-topic questions); (2) the model is instructed and LoRA-trained to "
                    "answer only from the context and otherwise to reply with a fixed refusal sentence. The 36 "
                    "pytest tests check section coverage, pages, chunk sizes, removed footnotes, citations, both "
                    "refusal paths, the serving payload format and the Compose/Kubernetes/Jenkins files; the same "
                    "tests run in the Jenkins 'Tests' stage."
                ),
            },
            {
                "title": "Step 2.3: Streamlit GUI: answer with PDF citations",
                "commands": ["docker compose up -d", "Start-Process http://127.0.0.1:8501"],
                "figures": [("web_streamlit_answer.png", "Answer from Qwen 1.5B with the citation [Section 4, page 3] and the retrieved passages")],
                "explanation": (
                    "app/streamlit_app.py is a chat interface. The sidebar has sliders for the number of "
                    "retrieved chunks, the refusal threshold and the maximum number of new tokens, and shows the "
                    "status of ChromaDB (41 chunks indexed at start-up by app/ingest.py) and of the MLflow model "
                    "server. For the question about the punishment for illegal possession, ChromaDB returned "
                    "Section 4 (similarity 0.68) as best passage and Qwen answered with the citation "
                    "'[Section 4, page 3]'; the citations line and the expander list every retrieved passage with "
                    "section, heading, page and similarity."
                ),
            },
            {
                "title": "Step 2.4: Streamlit GUI: polite refusal",
                "figures": [("web_streamlit_refusal.png", "Off-topic question refused: best similarity 0.14 < 0.30, no LLM call")],
                "explanation": (
                    "A question that the Act cannot answer ('Who won the cricket world cup in 2011?') has a best "
                    "similarity of only 0.14, so the assistant refuses politely in 0.15 s without calling the "
                    "language model. Questions that are close to the topic but not answered by the passages reach "
                    "the model, which then replies with the same refusal sentence (second refusal layer)."
                ),
            },
        ],
    },
    # ------------------------------------------------------------------ Task 3
    {
        "title": "Task 3: MLflow Tracking, Model Registry and Model Serving",
        "steps": [
            {
                "title": "Step 3.1: LoRA fine-tuning of Qwen2.5-1.5B-Instruct on the CPU, tracked in MLflow",
                "commands": [
                    "$env:MLFLOW_TRACKING_URI = \"http://127.0.0.1:5050\"",
                    ".\\.venv\\Scripts\\python.exe mlflow\\train_lora.py --steps 24 --max-len 384 --val-size 6",
                ],
                "figures": [
                    ("fig10_lora_training.png", "Real LoRA fine-tune: 24 steps, validation loss 0.7125 → 0.5235 in 13.4 min"),
                    ("web_mlflow_lora_metrics.png", "MLflow Tracking: metrics of run lora-r8-steps24 (loss, step time, memory)"),
                    ("web_mlflow_experiments.png", "Experiment p5-lora-finetune: the finished run and the earlier failed attempts"),
                ],
                "explanation": (
                    "The training dataset data/train/qa_pairs.jsonl contains 50 question/answer pairs written "
                    "from the Act: 42 answerable questions whose answers end with '[Section N, page P]' and 8 "
                    "off-topic questions whose target is the refusal sentence. mlflow/train_lora.py retrieves "
                    "the top-2 chunks for every question (exactly as in the app), builds the chat prompt and "
                    "trains a PEFT LoRA adapter (rank 8, alpha 16, on q_proj and v_proj: 1,089,536 trainable "
                    "parameters = 0.07 % of 1.54 billion) with AdamW (lr 2e-4), loss only on the answer tokens. "
                    "Parameters, the loss of every step, step time, memory, validation loss before/after, the "
                    "dataset and the adapter are logged to MLflow. Result: validation loss 0.7125 → 0.5235 after "
                    "24 steps (13.4 minutes, peak 4.8 GB RAM). Problems faced: (1) loading the 3 GB bf16 model "
                    "with from_pretrained made the 8 GB laptop page heavily (an Oracle database also runs), so "
                    "the weights are memory-mapped directly from model.safetensors; (2) bf16 matrix "
                    "multiplications on this CPU (AVX2, no AVX-512) are a slow single-threaded fallback (about "
                    "2 minutes per forward pass), so each frozen layer computes in fp32 per call while the weights "
                    "stay bf16 (8 s per forward); (3) artifact upload to the Windows MLflow server failed with "
                    "HTTP 500 until the artifact destination was given as a file:/// URI. The earlier failed / "
                    "killed runs are visible in the experiment and are kept as honest history. A full 1.5B "
                    "fine-tune is not possible on this hardware; LoRA with 24 steps is a small but real fine-tune."
                ),
            },
            {
                "title": "Step 3.2: Register Qwen + LoRA adapter in the MLflow Model Registry",
                "commands": [".\\.venv\\Scripts\\python.exe mlflow\\register_model.py --alias production"],
                "figures": [
                    ("fig11_register_model.png", "Adapter converted to GGUF and registered as p5-qwen-realestate version 2, alias production"),
                    ("web_mlflow_registry.png", "MLflow Model Registry: p5-qwen-realestate with versions 1 and 2, alias @production on version 2"),
                    ("web_mlflow_model_version.png", "Version 2: tags (base model, adapter, LoRA run) and the input/output schema"),
                ],
                "explanation": (
                    "mlflow/register_model.py downloads the LoRA adapter from the training run, converts it to a "
                    "GGUF LoRA adapter with llama.cpp's convert_lora_to_gguf.py and logs an MLflow pyfunc model "
                    "(mlflow/p5_model/qwen_pyfunc.py) with the artifacts config.json, the PEFT adapter and the "
                    "GGUF adapter and an explicit signature (input: question, context; output: answer, refused, "
                    "generated_tokens, latency_s). It is registered as 'p5-qwen-realestate', gets a description "
                    "and tags and the alias 'production', which the serving container loads. The 1.1 GB base "
                    "weights (official Qwen2.5-1.5B-Instruct GGUF Q4_K_M) are not copied into every model version; "
                    "they are mounted read-only into the server and pinned by revision in config.json. Problems "
                    "faced: (1) mlflow.pyfunc.log_model calls load_context while saving, which loaded llama.cpp "
                    "on Windows and crashed; the model now loads lazily during registration; (2) version 1 did "
                    "not load in the Linux container because MLflow stored the artifact paths with Windows "
                    "backslashes ('artifacts\\\\config.json'); the model code now normalises the separators, and "
                    "version 2 (with a unit test for this case) became @production."
                ),
            },
            {
                "title": "Step 3.3: MLflow experiments for the RAG settings (retrieval evaluation)",
                "commands": [".\\.venv\\Scripts\\python.exe mlflow\\evaluate_rag.py --sweep"],
                "figures": [
                    ("fig12_rag_sweep.png", "27 RAG configurations (chunk size × top-k × threshold) evaluated and logged"),
                    ("web_mlflow_rag_eval.png", "Experiment p5-rag-evaluation in MLflow"),
                ],
                "explanation": (
                    "data/eval/eval_questions.jsonl has 15 answerable questions with the expected section, page "
                    "and keywords and 5 unanswerable questions. evaluate_rag.py --sweep re-indexes the PDF with "
                    "chunk sizes 600/900/1400 characters and measures, for top-k 2/3/4 and refusal thresholds "
                    "0.25/0.30/0.35, the section hit rate, page hit rate, mean reciprocal rank and refusal "
                    "accuracy; every configuration is one MLflow run. Chunks of 600 or 900 characters found the "
                    "right section for 86.7 % of the questions and refused 95 % correctly, while 1400-character "
                    "chunks dropped to 73-80 %. The app therefore uses 900-character chunks, top-k 3 and "
                    "threshold 0.30."
                ),
            },
            {
                "title": "Step 3.4: MLflow Model Serving",
                "commands": [
                    "Invoke-RestMethod http://127.0.0.1:5001/health",
                    "Invoke-RestMethod -Method Post -Uri http://127.0.0.1:5001/invocations -ContentType 'application/json' -Body $body",
                    "(Invoke-WebRequest http://127.0.0.1:5001/metrics).Content",
                ],
                "figures": [("fig15_serving_api.png", "MLflow scoring server: cited answer in 6.7 s, refusal for an empty context, Prometheus metrics")],
                "explanation": (
                    "The container p5-model-serving runs MLflow's own scoring server (mlflow.pyfunc.scoring_server, "
                    "endpoints /invocations, /ping, /version) for models:/p5-qwen-realestate@production, loaded "
                    "from the MLflow server. mlflow/serve.py wraps it with /health and /metrics and returns 503 "
                    "until the model is loaded. Inference uses llama.cpp (llama-cpp-python compiled for AVX2 in "
                    "the image) with the Q4_K_M base model and the LoRA adapter: about 1.3 GB RAM and 5-10 tokens "
                    "per second on this CPU. Problems faced: the bf16 Transformers model needed about 3.8 GB and "
                    "did not even answer within 17 minutes because of paging, and PyTorch int8 quantisation broke "
                    "the answers, so the 4-bit GGUF format was chosen; the prebuilt Windows llama.cpp wheel "
                    "crashed, so it is compiled inside the Linux image; two parallel requests on one llama.cpp "
                    "context timed out (HTTP 504 after MLflow's default 60 s), so generations are serialised "
                    "with a lock and the timeout is 180 s. A Postman collection for this API is in "
                    "docs/p5-model-serving.postman_collection.json."
                ),
            },
            {
                "title": "Step 3.5: Answer-quality evaluation through the served model",
                "commands": [".\\.venv\\Scripts\\python.exe mlflow\\evaluate_rag.py --answers --serving-url http://127.0.0.1:5001"],
                "figures": [("fig16_rag_answers.png", "20 questions through Streamlit's pipeline and MLflow serving: refusal accuracy 1.0, citation accuracy 0.87")],
                "explanation": (
                    "The full pipeline (ChromaDB retrieval + served Qwen + LoRA) answered the 20 evaluation "
                    "questions: all 15 answerable questions were answered (answered rate 1.0), 80 % of the answers "
                    "contain an expected keyword, 86.7 % cite the expected section, and all 5 unanswerable "
                    "questions were refused (refusal accuracy 1.0). Mean answer latency was 14.9 s (p95 17.4 s) "
                    "with about 24 generated tokens. The metrics and a table of all answers are logged in the "
                    "MLflow run 'answers-qwen-lora-served'."
                ),
            },
        ],
    },
    # ------------------------------------------------------------------ Task 4
    {
        "title": "Task 4: Dockerfiles and Docker Compose",
        "steps": [
            {
                "title": "Step 4.1: Build the images (Streamlit, MLflow, MLflow model serving)",
                "commands": ["docker compose build", "docker images --filter \"reference=p5-*\""],
                "figures": [("fig13_compose_build.png", "Images p5-streamlit, p5-mlflow and p5-model-serving built")],
                "explanation": (
                    "docker/Dockerfile.streamlit (python:3.12-slim, CPU-only PyTorch, the app and the "
                    "all-MiniLM-L6-v2 model baked into the image, non-root user, health check on "
                    "/_stcore/health); docker/Dockerfile.mlflow (MLflow 2.22.2 tracking server and registry with "
                    "SQLite backend, artifacts served by the server, Prometheus metrics exporter); "
                    "docker/Dockerfile.serving (multi-stage build that compiles llama-cpp-python for AVX2, then a "
                    "slim runtime with MLflow, the scoring wrapper, a non-root user and a /ping health check). The "
                    "model weights are never inside an image or in git: they are mounted read-only. Problem "
                    "faced: the MLflow container failed to start because pip installed SQLAlchemy 2.1, which "
                    "removed a class MLflow 2.22 imports; SQLAlchemy is now pinned to 2.0.59."
                ),
            },
            {
                "title": "Step 4.2: Start the stack with Docker Compose",
                "commands": ["docker compose up -d", "docker compose ps"],
                "figures": [("fig14_compose_up.png", "All six p5- containers running, health checks healthy, ports only on 127.0.0.1")],
                "explanation": (
                    "docker-compose.yml (project 'p5-llm', network 'p5-net') starts p5-chromadb, p5-mlflow, "
                    "p5-model-serving, p5-streamlit, p5-prometheus and p5-grafana. Every service has a memory and "
                    "CPU limit, named volumes keep the ChromaDB, Prometheus and Grafana data, and the MLflow store "
                    "is the project folder mlflow-data/ (the same store used during training). Model serving "
                    "waits until MLflow is healthy. All ports are published on 127.0.0.1 only: Streamlit 8501, "
                    "MLflow 5050, model serving 5001, ChromaDB 8001, Prometheus 9095, Grafana 3005."
                ),
            },
        ],
    },
    # ------------------------------------------------------------------ Task 5
    {
        "title": "Task 5: CI/CD with Jenkins",
        "steps": [
            {
                "title": "Step 5.1: Run Jenkins in Docker next to the Minikube cluster",
                "commands": [". .\\scripts\\env.ps1", "powershell -NoProfile -ExecutionPolicy Bypass -File scripts\\jenkins.ps1"],
                "figures": [("fig22_jenkins_up.png", "Jenkins image built, container p5-jenkins started, kubectl inside Jenkins reaches the p5 cluster")],
                "explanation": (
                    "jenkins/Dockerfile extends jenkins/jenkins:lts with the Docker CLI, kubectl and a Python "
                    "virtual environment for the tests, and installs the pipeline plugins. An init script creates "
                    "the job 'p5-llm-deployment' (Pipeline script from SCM: the GitHub repository, branch main, "
                    "jenkins/Jenkinsfile). scripts/jenkins.ps1 starts the container on the Minikube network with "
                    "the UI on 127.0.0.1:8095; the kubeconfig and the TLS certificates of the cluster's Docker "
                    "daemon are copied to D:\\p5-data\\jenkins (outside the repository) and mounted read-only."
                ),
            },
            {
                "title": "Step 5.2: Declarative pipeline: Checkout, Build, Tests, Push, Deploy",
                "code_file": "jenkins/Jenkinsfile",
                "figures": [
                    ("web_jenkins_stage_view.png", "Jenkins stage view of the real pipeline run"),
                    ("web_jenkins_console.png", "Console output: deployment, rollout and smoke test"),
                ],
                "explanation": (
                    "The pipeline is declarative and runs 'Pipeline script from SCM', so every build checks out "
                    "main from GitHub. Build images: docker build runs against the Docker daemon inside the "
                    "Minikube node (DOCKER_HOST over TLS), and the three images are tagged with the build number. "
                    "Tests: the pytest suite (RAG chunking, refusal logic, pyfunc model, deployment files) runs "
                    "in Jenkins and the JUnit report is published (36 tests, the Test Result Trend in the figure). "
                    "Push: the images go to the local registry of the cluster (localhost:5000, Minikube registry "
                    "addon), not to Docker Hub. Deploy: kubectl apply -k k8s, kubectl set image to the new tag and "
                    "rollout status for every Deployment; model serving is scaled up only after ChromaDB, MLflow "
                    "and Streamlit are ready. Smoke test: health checks of Streamlit and MLflow and a real "
                    "/invocations request whose answer must mention Punjab ('It extends to whole of the Punjab. "
                    "[Section 1, page 2]', 17 tokens). Problems faced: build #1 built, tested and pushed "
                    "successfully but the deploy timed out, because chromadb/chroma had to be pulled from Docker "
                    "Hub (9 min) and the MLflow pod was killed by its liveness probe while it was still starting "
                    "on the overloaded laptop. Fixes: startup probes (no liveness kill during start-up), longer "
                    "probe timeouts, longer rollout timeouts and a step that pre-pulls the third-party images. "
                    "Build #2 failed because that pre-pull called Docker Hub even for images that were already "
                    "present and Docker Hub timed out; it now pulls only missing images. Build #3 passed all "
                    "stages (23 min, the deployment stage alone 17 min because all pods start on a laptop with "
                    "about 0.5 GB of free RAM). During build #3 I scaled Grafana and model serving to 0 by hand "
                    "to let the core pods start; this staggered start is now part of the manifests and the "
                    "pipeline (model serving starts at 0 replicas and the pipeline scales it up)."
                ),
            },
        ],
    },
    # ------------------------------------------------------------------ Task 6
    {
        "title": "Task 6: Kubernetes Deployment on Minikube",
        "steps": [
            {
                "title": "Step 6.1: Create the Minikube cluster (profile p5)",
                "commands": [". .\\scripts\\env.ps1", "powershell -NoProfile -ExecutionPolicy Bypass -File scripts\\k8s-up.ps1 -Memory 4800mb"],
                "figures": [("fig20_minikube_start.png", "Minikube profile p5: Kubernetes v1.34.0, Docker runtime, registry and metrics-server addons")],
                "explanation": (
                    "scripts/env.ps1 sets an own MINIKUBE_HOME (D:\\p5-data\\minikube) and KUBECONFIG, so the "
                    "clusters of the earlier projects and ~/.kube/config are not touched. The cluster uses the "
                    "Docker driver, 4 CPUs and 4.8 GB RAM, the Docker container runtime (so Jenkins can build "
                    "images directly in the node) and the 'registry' addon as local image registry. Problem "
                    "faced: Minikube 1.39 created the first cluster with the containerd runtime, where the "
                    "node has no Docker daemon for the Jenkins builds; the cluster was recreated with "
                    "--container-runtime=docker."
                ),
            },
            {
                "title": "Step 6.2: Model weights, MLflow store and Secret",
                "commands": [
                    "powershell -NoProfile -ExecutionPolicy Bypass -File scripts\\k8s-seed.ps1",
                    "kubectl create namespace p5-llm",
                    "kubectl -n p5-llm create secret generic p5-secrets --from-literal=GRAFANA_ADMIN_PASSWORD=admin",
                ],
                "figures": [("fig21_k8s_seed.png", "Qwen GGUF (1.1 GB) and MLflow store (64 MB) copied to the node; Secret p5-secrets created")],
                "explanation": (
                    "The 1.1 GB base model and the MLflow store (experiments and registered model) are copied once "
                    "to /data on the node and mounted with hostPath volumes, so they are neither in an image nor in "
                    "git. Configuration (MLflow/ChromaDB URLs, model URI, RAG settings, threads, timeout) is in the "
                    "ConfigMap p5-config; the Grafana admin password is in the Secret p5-secrets, created at deploy "
                    "time and never committed (k8s/secret.example.yaml is only a template). Problem faced: "
                    "'docker cp' into the node returned success but wrote nothing, so the files are streamed as a "
                    "tar archive through 'docker exec'."
                ),
            },
            {
                "title": "Step 6.3: Deployments, Services, ConfigMaps and Secrets",
                "commands": ["kubectl -n p5-llm get deployments,pods,services -o wide", "kubectl -n p5-llm get configmaps,secrets"],
                "figures": [("fig25_k8s_get.png", "Deployments and Services for Streamlit, MLflow, model serving, ChromaDB, Prometheus and Grafana")],
                "explanation": (
                    "k8s/ contains one file per component with a Deployment and a Service: chromadb.yaml (with a "
                    "PersistentVolumeClaim for the index), mlflow.yaml (tracking server and registry on the seeded "
                    "store), model-serving.yaml (MLflow serving of models:/p5-qwen-realestate@production), "
                    "streamlit.yaml (an init container indexes the PDF into ChromaDB before the app starts) and "
                    "monitoring.yaml (Prometheus and Grafana), plus 01-configmap.yaml, the Grafana and Prometheus "
                    "ConfigMaps and the Secret created at deploy time; kustomization.yaml ties them together. "
                    "Streamlit, MLflow, model serving, Prometheus and Grafana are NodePort services (30851, "
                    "30500, 30501, 30909, 30300); ChromaDB is internal (ClusterIP). Every container has requests "
                    "and limits, readiness and liveness probes and a startup probe. The figure shows all six "
                    "Deployments 1/1 with the images from the local registry (localhost:5000/p5-streamlit:3, the "
                    "tag of Jenkins build #3). Problem faced: on the overloaded laptop the node briefly became "
                    "NotReady and probes with the default 1 s timeout restarted healthy pods; probe timeouts were "
                    "raised to 10 s (restarts are visible in the RESTARTS column)."
                ),
            },
            {
                "title": "Step 6.4: Streamlit on Kubernetes in the browser",
                "commands": [
                    "minikube -p p5 ip",
                    "docker run -d --rm --name p5-k8s-proxy --network p5 -p 127.0.0.1:18501:18501 -v \"D:/Mlops project 5/docs/tools:/t:ro\" python:3.12-slim python /t/tcp_proxy.py 18501 192.168.58.2 30851",
                    "Start-Process http://127.0.0.1:18501",
                ],
                "figures": [("web_k8s_streamlit.png", "Streamlit served from the Kubernetes cluster answers with citations")],
                "explanation": (
                    "The Streamlit NodePort service (30851) of the cluster is opened in the browser. On this "
                    "Windows laptop with the Docker driver the node IP (192.168.58.2) is not reachable from the "
                    "host, and both 'minikube service --url' and 'kubectl port-forward' dropped Streamlit's "
                    "websocket under load, so a small TCP forwarder container on the Minikube network "
                    "(docs/tools/tcp_proxy.py) forwards 127.0.0.1:18501 to the NodePort. The answer comes from "
                    "the pods in the cluster: ChromaDB with the 41 indexed chunks, the MLflow-served Qwen + LoRA "
                    "model ('The Lahore High Court hears appeals against Tribunal decisions. [Section 19, page 9]', "
                    "20 tokens in 5.8 s). The 104 s retrieval time is the one-time loading of the embedding model "
                    "in the new pod; later questions take well under a second for retrieval."
                ),
            },
        ],
    },
    # ------------------------------------------------------------------ Task 7
    {
        "title": "Task 7: Monitoring with Prometheus and Grafana",
        "steps": [
            {
                "title": "Step 7.1: Prometheus scrapes model serving, the app and MLflow",
                "code_file": "monitoring/prometheus/prometheus.yml",
                "figures": [("web_prometheus_targets.png", "Prometheus targets: p5-model-serving, p5-streamlit, p5-mlflow and prometheus are UP")],
                "explanation": (
                    "The model server exports p5_serving_requests_total{path,status}, the request latency "
                    "histogram, generated tokens, requests in flight, model loaded / load time and process memory. "
                    "The Streamlit app exports questions by outcome (answered, refused, error), end-to-end latency, "
                    "retrieval time and best similarity, and every 15 s probes ChromaDB, MLflow and model serving "
                    "(p5_app_dependency_up), because their health endpoints are not in Prometheus format. MLflow "
                    "exports its own Flask metrics. monitoring/prometheus/alerts.yml defines alerts for a target "
                    "that is down, a model that is not loaded, 5xx errors and slow answers."
                ),
            },
            {
                "title": "Step 7.2: Grafana dashboard (provisioned from files)",
                "commands": [".\\.venv\\Scripts\\python.exe monitoring\\grafana\\build_dashboard.py", "Start-Process http://127.0.0.1:3005"],
                "figures": [("web_grafana_dashboard.png", "Grafana dashboard with the real traffic of the evaluation: health, requests, latency, tokens/s, memory")],
                "explanation": (
                    "The data source and the dashboard are provisioned from monitoring/grafana (no manual "
                    "clicks); the same files are used by Kubernetes through ConfigMaps. The dashboard shows the "
                    "scrape targets, whether the Qwen model is loaded, the dependency health seen by the app, "
                    "requests per minute by status, /invocations latency (p50, p95, mean), generated tokens per "
                    "second, totals, memory of the model server and of Streamlit, and the app's questions by "
                    "outcome and answer time. The 15 '5xx' responses counted are the 503 answers of /ping while "
                    "the model was still loading. Problem faced: Grafana was extremely slow (10-35 s per API "
                    "call) because its database was not on the volume and it was limited to 0.5 CPU on a "
                    "memory-starved Docker VM; the volume path was fixed and the CPU limit raised to 1.0, after "
                    "which queries took 0.04-0.3 s."
                ),
            },
        ],
    },
    # ------------------------------------------------------------------ conclusion
    {
        "title": "Conclusion",
        "steps": [
            {
                "title": "Summary and lessons learned",
                "explanation": (
                    "The project implements every box of the assignment diagram. A real LoRA fine-tune of "
                    "Qwen2.5-1.5B-Instruct ran on the CPU (validation loss 0.7125 to 0.5235) and was tracked in "
                    "MLflow; the model with its adapter was registered in the MLflow Model Registry (version 2, "
                    "alias production) and served with MLflow model serving on llama.cpp (4-bit GGUF, about "
                    "1.3 GB of RAM). The Streamlit GUI retrieves passages from ChromaDB with a Sentence "
                    "Transformer, answers only from the Act with section and page citations and refuses other "
                    "questions (refusal accuracy 1.0 and citation accuracy 0.867 on the 20-question evaluation). "
                    "The stack runs with Docker Compose and on Minikube, deployed by a Jenkins pipeline that "
                    "checks out from GitHub, builds, tests, pushes to a local registry, deploys and smoke-tests "
                    "the model, and Prometheus and Grafana monitor model serving and application health.\n\n"
                    "Lessons learned: on an 8 GB CPU-only laptop the main engineering problem is memory, not code. "
                    "Quantisation (GGUF Q4_K_M), memory-mapped weights, small resource limits, startup probes and "
                    "a staggered start were needed for the system to run at all. Several problems only appeared "
                    "in the real deployment (Windows path separators inside the MLflow model, an incompatible "
                    "SQLAlchemy release, concurrent requests on one llama.cpp context, liveness probes killing "
                    "slow-starting pods), which shows why the pipeline ends with a real smoke test rather than "
                    "only unit tests."
                ),
            },
        ],
    },
]
