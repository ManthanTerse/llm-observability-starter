# Demo Guide

This guide walks through running the LLM Observability Starter Kit locally and exploring telemetry in Grafana.

## 1. Prerequisites

Make sure you have:

- Docker Desktop installed and running.
- Python 3.11 or later.
- `uv` installed.
- The repository cloned locally.

## 2. Configure the environment

From the project root, copy the example environment file:

```bash
cp .env.example .env
```

Set `OPENAI_API_KEY`, `GROK_API_KEY`, `HEALER_TOKEN`, and `GRAFANA_ADMIN_PASSWORD` in `.env` before starting. All model calls use live providers.

## 3. Start the stack

Run:

```bash
docker compose up --build
```

This starts FastAPI, Grafana LGTM, standalone Prometheus, Blackbox Exporter, and the Healer service.

Wait for the containers to initialize.

## 4. Open Grafana

Visit:

http://localhost:3000

Use the credentials configured by the local Grafana setup.

Grafana provides the interface for exploring telemetry and visualizing application behavior.

## 5. Generate sample traffic

Run a bounded chaos scenario (the API calls still use live providers):

```bash
uv run python loadgen/loadgen.py --scenario bad_retrieval --duration 30
```

Available scenarios are `prompt_injection`, `rate_limit`, `runaway`, `bad_retrieval`, and `huge_prompt`. Grafana is at `http://localhost:3000`, Prometheus at `http://localhost:9090`, the app at `http://localhost:8000`, and the Healer at `http://localhost:9000`.

## 6. Explore observability data

In Grafana, explore the telemetry collected from the demo application.

Focus on:

- **Traces:** Follow application execution and inspect individual operations.
- **Latency:** Understand how long requests and operations take.
- **Token usage:** Inspect available model usage attributes.
- **Errors:** Investigate failed operations and exceptions.
- **Logs and metrics:** Correlate application behavior with the available telemetry.

The exact data visible depends on which telemetry the demo application generates.

## 7. Understand the architecture

The local setup uses the following flow:

1. The demo application generates telemetry.
2. The instrumentation SDK creates OpenTelemetry spans.
3. OTLP sends telemetry to the OpenTelemetry Collector.
4. The Grafana LGTM stack processes and stores the telemetry.
5. Grafana provides the interface for exploring traces, metrics, and logs.

The stack uses `grafana/otel-lgtm`, which provides Grafana, Tempo, Loki, Prometheus, and an OpenTelemetry Collector.

## 8. Optional: Grafana MCP integration

The project also supports integration with the Grafana MCP server (`mcp-grafana`).

Teams are expected to configure their MCP-compatible client to connect to the local Grafana instance:

```text
http://localhost:3000
```

Start the observability stack before configuring the MCP server.

For installation, authentication, and client setup, refer to the official [Grafana MCP repository](https://github.com/grafana/mcp-grafana).

## 9. Stop the stack

When you finish the demo, stop the containers:

```bash
docker compose down
```

To remove the stack's persistent volumes as well:

```bash
docker compose down -v
```

**Note:** The second command deletes persistent local telemetry data. Use it only when you want a clean reset.
