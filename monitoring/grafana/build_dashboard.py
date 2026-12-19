"""Generate monitoring/grafana/dashboards/p5-llm.json (Grafana dashboard provisioned from file).

python monitoring/grafana/build_dashboard.py
"""
import json
from pathlib import Path

DS = {"type": "prometheus", "uid": "p5-prometheus"}
panels, pid = [], 0


def panel(kind, title, exprs, x, y, w, h, unit=None, legend=None, extra=None):
    global pid
    pid += 1
    p = {"id": pid, "type": kind, "title": title, "datasource": DS,
         "gridPos": {"x": x, "y": y, "w": w, "h": h},
         "targets": [{"refId": chr(65 + i), "datasource": DS, "expr": e,
                      "legendFormat": (legend[i] if legend else "")} for i, e in enumerate(exprs)],
         "fieldConfig": {"defaults": {}, "overrides": []}, "options": {}}
    if unit:
        p["fieldConfig"]["defaults"]["unit"] = unit
    if kind == "stat":
        p["options"] = {"reduceOptions": {"calcs": ["lastNotNull"]}, "colorMode": "background",
                        "graphMode": "none", "textMode": "value_and_name"}
    if kind == "timeseries":
        p["fieldConfig"]["defaults"]["custom"] = {"lineWidth": 2, "fillOpacity": 10, "showPoints": "auto"}
        p["options"] = {"legend": {"displayMode": "list", "placement": "bottom"}, "tooltip": {"mode": "multi"}}
    if extra:
        for k, v in extra.items():
            p["fieldConfig"]["defaults"][k] = v
    panels.append(p)


UPDOWN = {"mappings": [{"type": "value", "options": {"0": {"text": "DOWN", "color": "red"},
                                                     "1": {"text": "UP", "color": "green"}}}],
          "thresholds": {"mode": "absolute", "steps": [{"color": "red", "value": None},
                                                         {"color": "green", "value": 1}]}}

# row 1: health
panel("stat", "Scrape targets up", ["up"], 0, 0, 8, 5, legend=["{{job}}"], extra=UPDOWN)
panel("stat", "Qwen model loaded (serving)", ["p5_serving_model_loaded"], 8, 0, 4, 5, extra=UPDOWN)
panel("stat", "App dependencies (probed by Streamlit)", ["p5_app_dependency_up"], 12, 0, 8, 5,
      legend=["{{dependency}}"], extra=UPDOWN)
panel("stat", "Requests in flight", ["sum(p5_serving_inflight_requests)"], 20, 0, 4, 5)
# row 2: model serving
panel("timeseries", "Model serving requests / min by status",
      ['sum by (status) (rate(p5_serving_requests_total{path="/invocations"}[2m])) * 60'], 0, 5, 12, 8,
      unit="reqpm", legend=["HTTP {{status}}"])
panel("timeseries", "Model serving latency (/invocations)",
      ['histogram_quantile(0.5, sum by (le) (rate(p5_serving_request_latency_seconds_bucket{path="/invocations"}[5m])))',
       'histogram_quantile(0.95, sum by (le) (rate(p5_serving_request_latency_seconds_bucket{path="/invocations"}[5m])))',
       'sum(rate(p5_serving_request_latency_seconds_sum{path="/invocations"}[5m])) / '
       'sum(rate(p5_serving_request_latency_seconds_count{path="/invocations"}[5m]))'],
      12, 5, 12, 8, unit="s", legend=["p50", "p95", "mean"])
# row 3: generation + app
panel("timeseries", "Generated tokens / s", ["sum(rate(p5_serving_generated_tokens_total[2m]))"], 0, 13, 8, 7,
      unit="short", legend=["tokens/s"])
panel("stat", "Totals", ["sum(p5_serving_requests_total{path=\"/invocations\"})",
                         "sum(p5_serving_generated_tokens_total)",
                         "sum(p5_serving_requests_total{status=~\"5..\"}) or vector(0)"], 8, 13, 8, 7,
      legend=["invocations", "generated tokens", "serving errors (5xx)"])
panel("timeseries", "Serving memory (RSS)", ['process_resident_memory_bytes{job="p5-model-serving"}',
                                              'process_resident_memory_bytes{job="p5-streamlit"}'],
      16, 13, 8, 7, unit="bytes", legend=["model serving", "streamlit"])
panel("timeseries", "App questions by outcome (per 10 min)",
      ["sum by (outcome) (increase(p5_app_queries_total[10m]))"], 0, 20, 12, 8, legend=["{{outcome}}"])
panel("timeseries", "App end-to-end answer time",
      ["histogram_quantile(0.95, sum by (le) (rate(p5_app_request_latency_seconds_bucket[10m])))",
       "histogram_quantile(0.5, sum by (le) (rate(p5_app_request_latency_seconds_bucket[10m])))"],
      12, 20, 12, 8, unit="s", legend=["p95", "p50"])

dash = {
    "uid": "p5-llm", "title": "P5 · LLM RAG – Model Serving & App Health", "tags": ["p5", "llm", "mlflow"],
    "timezone": "browser", "schemaVersion": 39, "version": 1, "refresh": "10s",
    "time": {"from": "now-1h", "to": "now"}, "panels": panels, "editable": False,
}
out = Path(__file__).parent / "dashboards" / "p5-llm.json"
out.parent.mkdir(exist_ok=True)
out.write_text(json.dumps(dash, indent=2), encoding="utf-8")
print(out, len(panels), "panels")

# Kubernetes (kustomize configMapGenerator can only read files below k8s/): copy dashboard + provisioning
import shutil  # noqa: E402
k8s = Path(__file__).resolve().parents[2] / "k8s" / "grafana"
k8s.mkdir(exist_ok=True)
shutil.copy(out, k8s / "p5-llm.json")
shutil.copy(Path(__file__).parent / "provisioning" / "datasources" / "prometheus.yml", k8s / "prometheus.yml")
shutil.copy(Path(__file__).parent / "provisioning" / "dashboards" / "dashboards.yml", k8s / "dashboards.yml")
print("copied to", k8s)
