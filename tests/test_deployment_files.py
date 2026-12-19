"""Static checks of Docker Compose, Kubernetes manifests, Prometheus and Grafana files."""
import json
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]


def load_all(path):
    return [d for d in yaml.safe_load_all(path.read_text(encoding="utf-8")) if d]


def test_compose_services_prefix_ports_and_limits():
    c = yaml.safe_load((ROOT / "docker-compose.yml").read_text(encoding="utf-8"))
    expected = {"p5-chromadb", "p5-mlflow", "p5-model-serving", "p5-streamlit", "p5-prometheus", "p5-grafana"}
    assert expected <= set(c["services"])
    for name, svc in c["services"].items():
        assert svc["container_name"].startswith("p5-")
        assert "mem_limit" in svc, f"{name} has no memory limit"
        for p in svc.get("ports", []):
            assert p.startswith("127.0.0.1:"), f"{name} publishes {p} on all interfaces"
    assert all(v["name"].startswith("p5-") for v in c["volumes"].values())


K8S_FILES = sorted((ROOT / "k8s").glob("*.yaml"))


@pytest.mark.parametrize("path", K8S_FILES, ids=lambda p: p.name)
def test_k8s_manifests_parse(path):
    for doc in load_all(path):
        assert doc["apiVersion"] and doc["kind"]
        if doc["kind"] != "Kustomization":
            assert doc["metadata"]["name"].startswith("p5-")


def test_k8s_has_deployment_and_service_for_each_component():
    docs = [d for p in K8S_FILES for d in load_all(p)]
    deps = {d["metadata"]["name"] for d in docs if d["kind"] == "Deployment"}
    svcs = {d["metadata"]["name"] for d in docs if d["kind"] == "Service"}
    for comp in ["p5-streamlit", "p5-mlflow", "p5-chromadb", "p5-model-serving", "p5-prometheus", "p5-grafana"]:
        assert comp in deps and comp in svcs, comp
    for d in docs:
        if d["kind"] == "Deployment":
            for ctr in d["spec"]["template"]["spec"]["containers"]:
                assert ctr["resources"]["limits"]["memory"], ctr["name"]
    streamlit_svc = next(d for d in docs if d["kind"] == "Service" and d["metadata"]["name"] == "p5-streamlit")
    assert streamlit_svc["spec"]["type"] == "NodePort"


def test_kustomization_lists_existing_files():
    k = yaml.safe_load((ROOT / "k8s" / "kustomization.yaml").read_text())
    for r in k["resources"]:
        assert (ROOT / "k8s" / r).exists(), r
    for g in k["configMapGenerator"]:
        for f in g["files"]:
            assert (ROOT / "k8s" / f).exists(), f


def test_prometheus_scrapes_serving_and_app():
    cfg = yaml.safe_load((ROOT / "monitoring/prometheus/prometheus.yml").read_text())
    jobs = {j["job_name"] for j in cfg["scrape_configs"]}
    assert {"p5-model-serving", "p5-streamlit", "p5-mlflow"} <= jobs


def test_grafana_dashboard_uses_provisioned_datasource():
    dash = json.loads((ROOT / "monitoring/grafana/dashboards/p5-llm.json").read_text(encoding="utf-8"))
    assert dash["uid"] == "p5-llm" and len(dash["panels"]) >= 8
    exprs = " ".join(t["expr"] for p in dash["panels"] for t in p["targets"])
    for metric in ["p5_serving_requests_total", "p5_serving_request_latency_seconds", "p5_app_queries_total",
                   "p5_serving_model_loaded", "up"]:
        assert metric in exprs
    assert (ROOT / "k8s/grafana/p5-llm.json").read_text(encoding="utf-8") == \
        (ROOT / "monitoring/grafana/dashboards/p5-llm.json").read_text(encoding="utf-8")


def test_jenkinsfile_has_required_stages():
    jf = (ROOT / "jenkins" / "Jenkinsfile").read_text(encoding="utf-8")
    for stage in ["Checkout", "Build images", "Tests", "Push to local registry", "Deploy to Kubernetes"]:
        assert f"stage('{stage}')" in jf


def test_training_dataset_is_valid():
    rows = [json.loads(line) for line in (ROOT / "data/train/qa_pairs.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len(rows) >= 40
    for r in rows:
        assert r["question"].endswith(("?", "."))
        if r["answer"] != "REFUSAL":
            assert f"[Section {r['section']}, page {r['page']}]" in r["answer"]
