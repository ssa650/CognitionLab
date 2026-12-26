# Model boundary

Install the providers extra for live runs. Configure credentials through the
environment of the trusted launcher. Do not put keys or endpoint URLs into
experiment JSON. Use the provider's exact model name in place of MODEL.

| Inspect model ID | Required environment | Constraints |
|---|---|---|
| mockllm/cognitionlab | none | Deterministic algorithm. Decoding settings have no effect. Usage is whitespace units. |
| openai/MODEL | OPENAI_API_KEY | Generation settings vary by endpoint. |
| anthropic/MODEL | ANTHROPIC_API_KEY | Leave seed off. Check thinking and temperature compatibility. |
| google/MODEL | GOOGLE_API_KEY | This launcher uses the API-key path. |
| deepseek/MODEL | DEEPSEEK_API_KEY | Inspect may map reasoning effort levels. |
| openai-api/lab/MODEL | LAB_BASE_URL and LAB_API_KEY | Use a dedicated service credential. Verify chat completions support. |
| ollama/MODEL | running local Ollama | Inspect defaults to localhost port 11434. Check environment overrides and model availability. |

The engine stores requested generation settings. Provider support and actual
reasoning compute can differ. Calls use Inspect with caching and automatic
retries disabled. A provider failure ends the episode. Configure a request
timeout, finite output limit, maximum calls per episode, temperature and
reasoning effort as applicable. Enable send_seed only where supported.
A live run requires explicit permission. Protect accounts with external limits.

Context uses deterministic whitespace units with an additional 12 UTF-8 bytes
per unit envelope for the whole prompt. Questions and options take priority.
Each estimate reserves the entire byte envelope plus 256 input tokens for
formatting and the configured maximum output at the supplied rates per million.
This is a planning estimate. Provider tokenization, caching, hidden effort,
price changes and billing rules can change the actual charge. Missing usage
is unknown. Inspect sample logs are restricted to mock runs. The exported
response includes an allowlisted choice and optional reported confidence.
No arbitrary tool or code execution is provided.

The optional smoke test reads an engine JSON string from LAB_LIVE_MODEL and
a positive dollar ceiling up to 0.05 from LAB_SMOKE_USD. Set credentials for
that model separately. Run `uv run --no-sync pytest -m live` only with consent.
Cache reads and writes count at the supplied input rate when reported separately.

The allowlist authorizes a model ID only. Review the launcher's provider
base URL overrides, Inspect defaults, proxies and credentials separately.
Even an Ollama ID can point beyond localhost. When Inspect returns a
model label in the expected identifier format, the call record includes
`reported_model`. Providers may echo an alias. This cannot prove a specific
backend revision. Live model clients close when the block ends, including
when an episode fails.
