# Inspect AI dependency audit

Checked 2026-12-25. CognitionLab can use a separate Python extension and an exact
dependency pin. Inspect supplies the evaluation engine, model adapters, scorers,
logs and viewer. The experiment conditions, simulated environments, interventions
and statistical design belong in CognitionLab. No upstream patch is required.

## Provenance

The [UK AI Security Institute repository](https://github.com/UKGovernmentBEIS/inspect_ai)
links to the [official guide](https://inspect.aisi.org.uk/) and the
[combined guide and reference](https://inspect.aisi.org.uk/llms-full.txt).
Those pages change over time. For version-specific behavior use
[release 0.3.298](https://github.com/UKGovernmentBEIS/inspect_ai/releases/tag/0.3.298),
commit `0ee33ae393bfa23ba064ab234c87a31d7670c7ab`. The
[changelog](https://github.com/UKGovernmentBEIS/inspect_ai/blob/0.3.298/CHANGELOG.md)
records five releases from December 1–16, 2026, including security fixes in 0.3.298.
The [MIT license](https://github.com/UKGovernmentBEIS/inspect_ai/blob/0.3.298/LICENSE)
credits the UK AI Security Institute (2024). Preserve its notice and permission
text if redistributing upstream code or substantial portions.

Downloaded both [PyPI release files](https://pypi.org/project/inspect-ai/0.3.298/#files)
and matched their SHA-256 digests to the [release metadata](https://pypi.org/pypi/inspect-ai/0.3.298/json).
The license hash covers the tagged Git file.

| File | SHA-256 |
| --- | --- |
| `inspect_ai-0.3.298-py3-none-any.whl` | `74532e9d991c64c68b1895a7d41a217998a6bced4506776afcaff4edacb5bf2e` |
| `inspect_ai-0.3.298.tar.gz` | `6d9abb714855689d49b4e2a801bc75f545e44029dfbd147ce4e01613d152a36e` |
| `LICENSE` | `c593c2afc81388521eaeb03f0d1a4b01bc3e5147ed9cb16c1f129e5be353b6af` |

## Integration boundaries

- **Episodes.** A `Task` pairs a dataset of `Sample` objects with a
  [solver](https://inspect.aisi.org.uk/solvers.html#custom-solvers) and a scorer.
  Instantiate per-episode state inside the async solver. Keep targets out of
  prompts. `await generate(state, tool_calls="none")` updates messages and output.
  Rebuild the visible prompt each turn when testing memory removal, since an
  unfiltered conversation can reintroduce withheld information.
- **Model calls.** The [mock adapter](https://github.com/UKGovernmentBEIS/inspect_ai/blob/0.3.298/src/inspect_ai/model/_providers/mockllm.py)
  accepts `get_model("mockllm/model", custom_outputs=callback)`. Return
  `ModelOutput.from_content(...)` from a function of input, tools, tool choice
  and config. A shared response iterator depends on execution order. Mock
  output tokens default to character counts and cannot establish inference cost.
- **Bounds.** [Generation controls](https://inspect.aisi.org.uk/models.html)
  include per-attempt `attempt_timeout`, request `timeout`, `max_retries`
  (zero for a single attempt), `max_tokens` and `cache=False`. Use a sample
  `time_limit` and explicit step and request ceilings, including verification
  calls. Treat interrupted runs and missing usage separately from zero scores.
- **Providers.** [Inspect adapters](https://inspect.aisi.org.uk/providers.html)
  include OpenAI and Anthropic with their respective SDKs and credentials.
  `ollama/<model>` uses the OpenAI Python SDK and defaults to
  `http://localhost:11434/v1`. Check endpoint overrides before assuming locality.
  `hf/local` needs a local model path and the Transformers stack.
- **Results.** [Read logs](https://inspect.aisi.org.uk/eval-logs.html) with
  `inspect_ai.log.read_eval_log`. Check `status`, completion counts, per-sample
  errors when available, `results.scores` and `stats.model_usage` by model.
  Use [Inspect View](https://inspect.aisi.org.uk/log-viewer.html) on a free port,
  e.g. `inspect view --host 127.0.0.1 --port 7576 --log-dir ./logs --no-trust-content`.

## Privacy check

A mock response contained a synthetic marker in `ContentReasoning` alongside a
visible `ContentText(text="A")`. With `reasoning_history="none"`,
`reasoning_summary="none"` and `log_model_api=False`, the solver saw just
`"A"` via `output.message.text`, **but the sample log retained the marker**.
[Text extraction](https://github.com/UKGovernmentBEIS/inspect_ai/blob/0.3.298/src/inspect_ai/model/_chat_message.py#L117-L135)
filters structured content. It cannot remove reasoning embedded in ordinary text.

Repeating with `log_samples=False` removed the marker and sample records from
the final log, retaining accuracy and aggregate usage. For real providers, use
strict validation and retain only explicitly allowed fields. Treat raw events,
error messages, intermediate files and provider storage as separate privacy
risks. This probe covered successful final logs only.

## Reproduce the upstream subset

Run in a fresh directory. Installation and checkout require network access.
The tests use the installed wheel and local fixtures. The OpenAI SDK and Moto
satisfy upstream test imports. No model credentials are required.

```sh
git clone --depth 1 --branch 0.3.298 https://github.com/UKGovernmentBEIS/inspect_ai.git inspect-src
cd inspect-src
git rev-parse HEAD
shasum -a 256 LICENSE
uv venv ../verify --python 3.12.12
export PATH="$PWD/../verify/bin:$PATH"
uv pip install --python ../verify/bin/python inspect-ai==0.3.298 'moto[server]==5.2.7' \
  openai==3.76.1 pytest==9.2.0 pytest-mock==3.17.0 pytest-dotenv==0.5.2 \
  pytest-timeout==2.4.0 pytest-xdist==3.9.0 trio==0.35.0
env -i PATH="$PATH" HOME="$PWD/../verify" python -m pytest -q --color=no \
  tests/dataset/test_dataset.py::test_dataset_metadata tests/model/test_mock_model_llm.py \
  tests/model/test_generate_attempt_timeout.py::test_generate_attempt_timeout_live_override \
  tests/model/test_log_model_api.py tests/solver/test_solver.py tests/solver/test_store.py \
  tests/scorer/test_metric.py tests/log/test_log_formats.py
```

On Python 3.12.12, **196 passed and 11 Trio variants skipped**. Repeating the
timeout test alone with `--runtrio` passed its Trio variant. An initial run
with `PYTHONPATH=src` failed the metric registry assertion because an uninstalled
source directory lacks the package namespace. Use the wheel as above.

Separate smoke checks verified a custom solver, log round-trip, and the Ollama
adapter against a loopback HTTP fixture reporting 9 input and 3 output tokens.
Inspect View returned HTTP 200 for the page and listed three fixture logs.
These checks cover neither real model inference nor the full upstream suite.
Repeat the privacy and compatibility checks before changing the pin.
