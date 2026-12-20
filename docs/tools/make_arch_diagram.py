"""Draw the architecture / workflow diagram of Project 5 (every box of the assignment diagram).

python docs/tools/make_arch_diagram.py  ->  docs/screenshots/arch_diagram.png
"""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "screenshots" / "arch_diagram.png"

BLUE, GREEN, ORANGE, PURPLE, GREY = "#DCE6F1", "#E2F0D9", "#FCE4D6", "#E4DFEC", "#EDEDED"
fig, ax = plt.subplots(figsize=(13, 7.6), dpi=130)
ax.set_xlim(0, 130)
ax.set_ylim(0, 76)
ax.axis("off")


def box(x, y, w, h, text, color, bold=False, size=9.5):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.4,rounding_size=1.2",
                                fc=color, ec="#404040", lw=1.1))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=size,
            fontweight="bold" if bold else "normal", wrap=True)
    return (x, y, w, h)


def arrow(a, b, label="", style="-|>", color="#303030", ls="-", rad=0.0, lx=0, ly=0):
    ax.add_patch(FancyArrowPatch(a, b, arrowstyle=style, mutation_scale=13, color=color, lw=1.3,
                                 linestyle=ls, connectionstyle=f"arc3,rad={rad}"))
    if label:
        ax.text((a[0] + b[0]) / 2 + lx, (a[1] + b[1]) / 2 + ly, label, fontsize=8, ha="center",
                color="#303030", style="italic")


def group(x, y, w, h, title, color):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.6,rounding_size=2",
                                fc=color, ec="#7F7F7F", lw=1, ls="--", alpha=0.45))
    ax.text(x + 1.2, y + h - 2.2, title, fontsize=9, fontweight="bold", color="#404040")


# outer containers
group(1, 1, 128, 74, "Docker Compose (p5-llm)  /  Kubernetes on Minikube profile p5 (namespace p5-llm)", GREY)
group(4, 40, 74, 31, "MLOps: training + MLflow (Task 3)", PURPLE)
group(4, 5, 74, 31, "RAG application (Task 2)", BLUE)
group(82, 5, 44, 31, "Monitoring (Task 7)", ORANGE)
group(82, 40, 44, 31, "CI/CD (Task 5)", GREEN)

# MLOps row
b_data = box(7, 55, 15, 9, "Training dataset\n50 Q&A pairs\n(data/train)", "white")
b_lora = box(26, 55, 15, 9, "LoRA fine-tuning\nPEFT r=8, CPU\n(train_lora.py)", "white")
b_track = box(45, 55, 14, 9, "MLflow Tracking\nparams, losses,\nRAG eval", "white")
b_reg = box(62, 55, 14, 9, "MLflow Model\nRegistry\np5-qwen-realestate\n@production", "white", size=7.8)
b_serve = box(45, 43, 31, 8, "MLflow Model Serving (/invocations)\nQwen2.5-1.5B-Instruct GGUF Q4_K_M\n+ LoRA adapter (llama.cpp)", "white", True, 8)

# RAG row
b_ui = box(7, 22, 18, 9, "Streamlit GUI\n(chat, sliders,\nservice status)", "white", True)
b_st = box(30, 22, 18, 9, "Sentence Transformer\nall-MiniLM-L6-v2\n(query embedding)", "white", size=8.5)
b_db = box(53, 22, 20, 9, "ChromaDB\n41 chunks of realestate.pdf\n(section + page metadata)", "white", size=8)
b_ans = box(7, 8, 41, 8, "Answer + PDF citations (Section N, page P)\nor polite refusal (similarity < 0.30 / model refusal)", "white", True, 7.6)
b_pdf = box(53, 8, 20, 8, "realestate.pdf\npypdf section/page chunks", "white", size=8)

# monitoring
b_prom = box(85, 22, 17, 9, "Prometheus\nscrapes /metrics\n(serving, app, MLflow)", "white", size=8.5)
b_graf = box(106, 22, 17, 9, "Grafana\ndashboard\n(provisioned)", "white", True)
ax.text(104, 12, "requests, latency, tokens/s, errors,\nmodel loaded, dependency health, RSS", ha="center",
        fontsize=8, style="italic")

# CI/CD
b_gh = box(85, 57, 17, 8, "GitHub\nLLM-Deployment", "white")
b_jen = box(106, 57, 17, 8, "Jenkins pipeline\n(declarative)", "white", True)
b_regi = box(85, 44, 17, 8, "Local registry\nlocalhost:5000", "white")
b_k8s = box(106, 44, 17, 8, "kubectl apply -k\nDeployments +\nServices", "white")

# arrows MLOps
arrow((22.4, 59.5), (25.6, 59.5))
arrow((41.4, 59.5), (44.6, 59.5), "logs", ly=1.2)
arrow((59.4, 59.5), (61.6, 59.5))
arrow((69, 54.6), (66, 51.4), "load @production", lx=6.5, ly=0.2)
# arrows RAG
arrow((25.4, 26.5), (29.6, 26.5), "question", ly=1.2)
arrow((48.4, 26.5), (52.6, 26.5), "vector", ly=1.2)
arrow((63, 16.4), (63, 21.6), "index", lx=3)
arrow((63, 31.4), (55, 42.6), "top-k chunks", rad=0.15, lx=5)
arrow((45, 46), (20, 31.4), "context + question", rad=0.2, lx=-6, ly=2)
arrow((16, 21.6), (16, 16.4))
# monitoring
arrow((102.4, 26.5), (105.6, 26.5))
arrow((76.4, 46), (93, 31.4), "/metrics", ls="--", color="#C55A11", rad=-0.15, lx=4, ly=2)
arrow((25.4, 24), (84.6, 24.5), "", ls="--", color="#C55A11", rad=0.25)
# CI/CD
arrow((102.4, 61), (105.6, 61), "checkout", ly=1.4)
arrow((114.5, 56.6), (102.5, 50.5), "build, test, push", rad=0.1, lx=-2, ly=1.5)
arrow((102.4, 48), (105.6, 48), "pull")
arrow((114.5, 43.6), (114.5, 36.5), "deploy", lx=3)

ax.set_title("Project 5 - Containerization of LLM: architecture and workflow", fontsize=12, fontweight="bold")
OUT.parent.mkdir(parents=True, exist_ok=True)
fig.savefig(OUT, bbox_inches="tight", facecolor="white")
print(OUT)
