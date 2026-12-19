"""Grafana alert receiver that diagnoses and applies a bounded provider override."""

import os
import time
from typing import Any

import httpx
from fastapi import FastAPI, HTTPException
from prometheus_client import CONTENT_TYPE_LATEST, Counter, generate_latest
from fastapi.responses import Response

app = FastAPI(title="LLM Healer")
ALERTS = Counter("healer_alerts_received_total", "Grafana alerts received", ["playbook"])


async def audit(client: httpx.AsyncClient, message: str) -> None:
    timestamp = str(time.time_ns())
    await client.post("http://otel-lgtm:3100/loki/api/v1/push", json={"streams": [{"stream": {"app": "healer", "level": "info"}, "values": [[timestamp, message]]}]})


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "healthy"}


@app.get("/metrics")
async def metrics() -> Response:
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.post("/alert")
async def alert(payload: dict[str, Any]) -> dict[str, Any]:
    alerts = payload.get("alerts", [])
    if not alerts:
        alerts = [payload]
    playbook = "unknown"
    for item in alerts:
        annotations = item.get("annotations", {})
        playbook = annotations.get("playbook", playbook)
        ALERTS.labels(playbook=playbook).inc()
    prometheus = os.getenv("PROMETHEUS_URL", "http://prometheus:9090")
    async with httpx.AsyncClient(timeout=8) as client:
        diagnosis = await client.get(f"{prometheus}/api/v1/query", params={"query": 'probe_success{job="blackbox"}'})
        diagnosis.raise_for_status()
        result = diagnosis.json()
        fallback = any(float(row["value"][1]) == 0 for row in result.get("data", {}).get("result", []))
        grafana_url = os.getenv("GRAFANA_URL", "http://otel-lgtm:3000")
        await client.post(f"{grafana_url}/api/annotations", json={"text": f"Alert Fired: {playbook}", "tags": ["alert"], "time": int(time.time() * 1000)}, auth=(os.getenv("GRAFANA_ADMIN_USER", "admin"), os.getenv("GRAFANA_ADMIN_PASSWORD", "admin")))
        applied = await client.put("http://demo-app:8000/admin/overrides", headers={"Authorization": f"Bearer {os.environ['HEALER_TOKEN']}"}, json={"model_fallback": True, "max_loop_iterations": 3, "ttl_seconds": 300})
        applied.raise_for_status()
        annotations = {"text": f"Healer override applied; playbook={playbook}; probe_failed={fallback}", "tags": ["healer", "override"], "time": int(time.time() * 1000)}
        await client.post(f"{grafana_url}/api/annotations", json=annotations, auth=(os.getenv("GRAFANA_ADMIN_USER", "admin"), os.getenv("GRAFANA_ADMIN_PASSWORD", "admin")))
        await audit(client, f"override applied playbook={playbook} blackbox_probe_failed={fallback}")
    return {"status": "override_applied", "playbook": playbook, "diagnosis": result}
