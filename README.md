# local-slm-router

Production-oriented, **OpenAI-compatible** inference gateway that routes each prompt to **local SLMs (Ollama)** or **frontier cloud APIs** using deterministic, explainable rules: PII guardrails, complexity scoring, and token thresholds—tuned via YAML, not code changes.

## Routing architecture

```mermaid
flowchart TD
  A[Incoming /v1/chat/completions] --> B[Flatten messages + token estimate]
  B --> C{PII / secrets detected?}
  C -->|yes| L[Route LOCAL\nreason: pii_detected]
  C -->|no| D{Input tokens >= cloud_escalate_tokens?}
  D -->|yes| CL[Route CLOUD\nreason: high_token_count]
  D -->|no| E{Complexity score >= escalate_score?}
  E -->|yes| CL2[Route CLOUD\nreason: high_complexity]
  E -->|no| F{Operational task keyword?}
  F -->|yes| L2[Route LOCAL\nreason: operational_task]
  F -->|no| G[Route LOCAL\nlow complexity / default]
  L --> H[Ollama or Mock backend]
  L2 --> H
  G --> H
  CL --> I[OpenAI-compatible cloud]
  CL2 --> I
  H --> J[Telemetry + response headers]
  I --> J
```

![slm-router CLI workflow](assets/demo.gif)

![explain + simulate telemetry](assets/cli-telemetry.svg)

## Quickstart (zero API keys)

```bash
git clone <your-fork> local-slm-router && cd local-slm-router
uv sync --dev
uv run slm-router serve
```

Open **http://localhost:8080/** for the live dashboard, or call the API:

```bash
curl -s http://localhost:8080/v1/chat/completions \
  -H "Content-Type: application/json" \
  -d '{"model":"auto","messages":[{"role":"user","content":"Summarize quarterly results in bullet points."}]}' \
  -D - | head
```

Response headers expose routing decisions:

| Header | Meaning |
|--------|---------|
| `X-Router-Target` | `local` or `cloud` |
| `X-Router-Model` | Model ID used downstream |
| `X-Router-Reason` | Policy reason code |
| `X-Estimated-Savings-USD` | Estimated savings vs cloud reference pricing |

### Drop-in OpenAI client

```python
from openai import OpenAI

client = OpenAI(
    base_url="http://localhost:8080/v1",
    api_key="not-needed-in-mock-mode",
)
print(client.chat.completions.create(
    model="auto",
    messages=[{"role": "user", "content": "Classify sentiment: great launch!"}],
).choices[0].message.content)
```

```bash
export OPENAI_BASE_URL=http://localhost:8080/v1
export OPENAI_API_KEY=local
```

## Policy configuration

Edit [`policies/default_routing.yaml`](policies/default_routing.yaml) to adjust:

- Token thresholds (`local_max_tokens`, `cloud_escalate_tokens`)
- Complexity keywords and `escalate_score`
- Local/cloud model IDs and **cost per 1M tokens** (for savings estimates)

Override path with `ROUTER_POLICY_PATH`.

## Modes

| Variable | Description |
|----------|-------------|
| `ROUTER_MODE=mock` | Offline simulation (default when no cloud keys) |
| `ROUTER_MODE=live` | Ollama for `local`, OpenAI-compatible HTTP for `cloud` |
| `OLLAMA_BASE_URL` | Default `http://127.0.0.1:11434` |
| `OPENAI_API_KEY` | Required for live cloud routes |
| `OPENAI_BASE_URL` | Upstream cloud API (default OpenAI) |

## CLI

```bash
uv run slm-router explain "My SSN is 123-45-6789"
uv run slm-router simulate --requests 25
uv run slm-router serve --port 8080
```

## Benchmark / savings (illustrative mock run)

| Workload mix | Local % | Est. savings vs all-cloud* |
|--------------|---------|----------------------------|
| Support triage + summarization | ~85% | High |
| PII-heavy tickets (emails, tokens) | 100% local | Privacy + cost |
| Architecture / reasoning prompts | ~0% local (cloud) | Quality-first |

\*Savings use `cost_per_million_tokens_usd` in policy YAML; local inference is priced at `$0` for comparison against reference cloud rates.

## API surface

- `POST /v1/chat/completions` — JSON or SSE (`stream: true`)
- `GET /v1/models`
- `GET /api/telemetry` — JSON metrics
- `GET /` — Tailwind observability dashboard

## Development

```bash
uv sync --dev
uv run ruff check .
uv run pytest -q
```

## License

MIT — see [LICENSE](LICENSE).