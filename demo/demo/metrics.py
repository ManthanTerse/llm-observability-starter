"""Prometheus metrics for the LLM request and recovery path."""

from prometheus_client import Counter, Gauge, Histogram

REQUESTS = Counter("llm_requests_total", "LLM requests", ["status", "model", "user_id"])
DURATION = Histogram("llm_request_duration_seconds", "Request latency", ["phase"])
TOKENS = Counter("llm_tokens_total", "Provider token usage", ["type", "model"])
COST = Counter("llm_cost_dollars_total", "Estimated model cost", ["model", "kind", "waste_type"])
INJECTIONS = Counter("llm_prompt_injection_total", "Prompt injection decisions", ["status", "user_id"])
FALLBACKS = Counter("llm_fallbacks_total", "Provider fallback attempts", ["from_model", "to_model", "reason"])
OVERRIDES = Gauge("llm_overrides_active", "Whether a healer override is active")
FAULTS = Counter("llm_faults_injected_total", "Chaos faults injected", ["scenario"])
FAITHFULNESS = Gauge("llm_judge_faithfulness_score", "Most recent asynchronous faithfulness score")
