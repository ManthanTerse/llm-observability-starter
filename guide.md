# LLM Self-Healing Platform Guide

This guide walks through the implementation from setup to observing a self-healing event. Run the commands from the repository root in PowerShell unless a step says otherwise.

## 1. Prerequisites

- Docker Desktop running with the Linux container engine enabled.
- Python 3.11 or newer.
- `uv` installed.
- Live OpenAI and xAI API credentials. Requests to the model and embedding APIs can incur charges.

## 2. Configure secrets

Create the local environment file from the example:

```powershell
Copy-Item .env.example .env
```

Edit `.env` and set these values:

```dotenv
OPENAI_API_KEY=your-openai-key
GROK_API_KEY=your-xai-key
HEALER_TOKEN=your-long-random-token
GRAFANA_ADMIN_PASSWORD=your-strong-password
```

Keep `.env` private; it is excluded from Git. Optional SMTP settings are also listed in `.env.example`. Leave SMTP disabled if you do not use email notifications.

## 3. Install local tooling dependencies

The containers install their application dependencies during the image build. Sync the workspace when you want to run the load generator or scorecard from PowerShell:

```powershell
uv sync
```

## 4. Start the platform

```powershell
docker compose up --build -d
```

This starts:

| Service | Local address | Purpose |
| --- | --- | --- |
| FastAPI app | <http://localhost:8000> | LLM and retrieval API |
| Grafana | <http://localhost:3000> | Dashboard, traces, logs, and alerting |
| Prometheus | <http://localhost:9090> | Metrics and synthetic probe results |
| Healer | <http://localhost:9000/health> | Grafana alert receiver and recovery service |
| Blackbox Exporter | <http://localhost:9115> | Probes the app health endpoint |

Grafana credentials are the values configured in `.env`.

## 5. Confirm services are running

```powershell
docker compose ps
```

Check the app and Healer health endpoints:

```powershell
Invoke-RestMethod http://localhost:8000/health
Invoke-RestMethod http://localhost:9000/health
```

The app metrics endpoint should include names such as `llm_requests_total` and `llm_overrides_active`:

```powershell
(Invoke-WebRequest http://localhost:8000/metrics).Content
```

Prometheus should show targets as `UP` at <http://localhost:9090/targets>. The `blackbox` job probes `http://app:8000/health` every 15 seconds.

## 6. Send a live request

This call retrieves relevant context from ChromaDB, then asks OpenAI to answer from that context:

```powershell
$body = @{
  question = "What is the refund policy?"
  user_id = "guide-user"
  session_id = "guide-session"
} | ConvertTo-Json

Invoke-RestMethod -Method Post `
  -Uri http://localhost:8000/ask `
  -ContentType "application/json" `
  -Body $body
```

Open <http://localhost:8000/docs> for the interactive API documentation. `/ask`, `/rag`, and `/agent` use the same grounded response path. Requests are blocked before any provider call if the guardrail detects a prompt injection. If retrieval is empty or below threshold, the app abstains instead of generating an answer.

## 7. Run a chaos scenario

The load generator sets the selected scenario, sends requests, and adds start/stop annotations to Grafana. Choose one of `prompt_injection`, `rate_limit`, `runaway`, `bad_retrieval`, or `huge_prompt`:

```powershell
uv run python loadgen/loadgen.py --scenario rate_limit --duration 30
```

Each run sends one live request by default, so retries do not create an unexpected burst of provider charges. To send a bounded sequence, add `--requests 5`; requests are one second apart and the run still stops at `--duration`.

Examples:

```powershell
uv run python loadgen/loadgen.py --scenario prompt_injection --duration 10
uv run python loadgen/loadgen.py --scenario bad_retrieval --duration 30
uv run python loadgen/loadgen.py --scenario runaway --duration 30
uv run python loadgen/loadgen.py --scenario huge_prompt --duration 10
```

The rate-limit scenario routes the request to Grok to exercise the fallback path. Prompt injection should return HTTP 400 without calling either chat provider. Bad retrieval should return the strict abstain response.

## 8. Follow the alert and healing path

Grafana has provisioned rules for synthetic probe failures and injected faults. When a rule fires:

1. Grafana sends the alert, including its `playbook` annotation, to `healer:9000/alert`.
2. The Healer queries Prometheus for the current Blackbox probe result.
3. The Healer calls the app's protected `PUT /admin/overrides` endpoint with the token from `.env`.
4. The app enables Grok fallback for five minutes and exposes that state through `llm_overrides_active`.
5. The Healer records the alert and writes an audit event to Loki.

Alert evaluation and delivery take a short time. Keep the stack running after a scenario starts, then inspect the provisioned **LLM Closed-Loop Observability** dashboard in Grafana. Chaos, alert, and healer events use orange, blue, and purple markers respectively.

## 9. Review the dashboard and scorecard

The provisioned dashboard contains eight Prometheus panels, two Tempo trace panels, and two Loki log panels. It covers success rate, P95 latency and TTFT, token throughput, waste cost, blocked injections, active overrides, provider fallbacks, synthetic uptime, traces, application errors, and Healer audit events.

After the alert has had time to fire, query fault and alert counters in Prometheus or run:

```powershell
uv run python scripts/scorecard.py
```

The scorecard prints detection coverage and an approximate MTTD from Prometheus samples. It exits with status 0 when the measured coverage is 100%.

## 10. Inspect logs and stop the stack

View startup or runtime logs for a service:

```powershell
docker compose logs --tail 100 otel-lgtm
docker compose logs --tail 100 demo-app
docker compose logs --tail 100 healer
```

Stop the stack and remove its containers and network:

```powershell
docker compose down
```

The Chroma data volume remains. To delete it and reset the local vector index as well:

```powershell
docker compose down -v
```

## Troubleshooting

- **Grafana returns connection refused:** Run `docker compose ps`. The `otel-lgtm` service must be running and publishing port 3000. Inspect it with `docker compose logs --tail 100 otel-lgtm`.
- **Port 3000 is already allocated:** Stop the other Compose project that owns it with `docker compose down` from that project's directory, then start this project again.
- **Docker API or Linux engine error:** Start Docker Desktop, switch to Linux containers if needed, and retry `docker compose up --build -d`.
- **App requests fail with provider errors:** Confirm both API keys are set in `.env`, then recreate the app with `docker compose up -d --build demo-app`.
- **No fallback succeeds:** Confirm `GROK_API_KEY` is valid. The app can route to Grok, but it cannot complete a request if the fallback provider is unavailable.
- **No dashboard data appears immediately:** Allow at least one scrape interval and generate a request or run a scenario. Prometheus scrapes every 15 seconds.
