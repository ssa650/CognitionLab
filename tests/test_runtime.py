import os

import pytest
from inspect_ai.log import read_eval_log
from inspect_ai.model import ContentReasoning, ContentText, ModelOutput, get_model
from pydantic import ValidationError

from cognitionlab.runtime import Answer, Engine, Halt, Limits, Session, connect, evaluate


def fixture(prompt):
    return Answer(answer="left" if "turn" in prompt.split() else "right", confidence=0.7)


def test_solver_scoring_and_isolation(tmp_path):
    rows = []

    async def run(key, model):
        session = Session(Engine(), Limits(), model, 42)
        decision = await session.ask(key, [], ["left", "right"])
        rows.append(decision.answer)
        assert len(session.calls) == 1
        return {
            "status": "ok",
            "events": session.calls,
            "metrics": {"accuracy": int(decision.answer == "left")},
        }

    evaluate(["turn", "forward"], connect(Engine(), fixture), run, tmp_path, offline=True)
    log = read_eval_log(str(next(tmp_path.glob("*.eval"))))
    assert sorted(rows) == ["left", "right"]
    assert log.status == "success" and log.results.scores[0].metrics["accuracy"].value == 0.5
    assert len(log.samples) == 2 and "trajectory" in log.samples[0].store


@pytest.mark.asyncio
async def test_context_and_call_budget():
    session = Session(Engine(), Limits(calls=1, context=48), connect(Engine(), fixture), 17)
    assert (
        await session.ask("turn", ["a " * 100000 + "last"], ["left", "right"])
    ).answer == "left"
    assert session.calls[0]["dropped"] > 99900
    assert "last" in session.calls[0]["prompt"]
    assert session.calls[0]["usage"]["input"] <= 48
    with pytest.raises(Halt, match="call_limit"):
        await session.ask("turn", [], ["left"])
    empty = Session(Engine(), Limits(), connect(Engine(), fixture), 1)
    with pytest.raises(Halt, match="question_too_long"):
        await empty.ask("x" * 9000, [], ["left"])
    assert not empty.calls


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "content",
    [
        '{"answer":"left","extra":"secret"}',
        '{"answer":"secret"}',
        "not json",
        '{"answer":"left","confidence":2}',
        '{"answer":"left","confidence":NaN}',
    ],
)
async def test_rejects_invalid_without_retention(content):
    model = get_model(
        "mockllm/model",
        custom_outputs=[ModelOutput.from_content("test", content)],
        memoize=False,
    )
    session = Session(Engine(), Limits(), model, 3)
    with pytest.raises(Halt, match="response_schema|unknown_action"):
        await session.ask("turn", [], ["left"])
    assert "secret" not in str(session.calls) and "response" not in session.calls[0]


@pytest.mark.asyncio
async def test_structured_content_and_rate_limit():
    def rate_limited(*args):
        raise RuntimeError("429 sensitive material")

    safe = ModelOutput.from_content(
        "test",
        [ContentReasoning(reasoning="sensitive"), ContentText(text='{"answer":"right"}')],
    )
    for outputs in ([safe], rate_limited):
        model = get_model("mockllm/model", custom_outputs=outputs, memoize=False)
        session = Session(Engine(), Limits(), model, 3)
        if outputs is rate_limited:
            with pytest.raises(Halt, match="provider_failure") as failure:
                await session.ask("move", [], ["right"])
            assert "sensitive" not in str(failure.value)
        else:
            assert (await session.ask("move", [], ["right"])).answer == "right"
        assert "sensitive" not in str(session.calls)


def test_engine_and_live_guards(monkeypatch):
    for bad in (
        {"id": "mockllm/other"},
        {"id": "openai/test"},
        {"id": "ollama/../foo"},
        {"id": "openai-api/other/test"},
        {"output_usd_m": 1},
        {"api_key": "value"},
    ):
        with pytest.raises(ValidationError):
            Engine(**bad)
    engine = Engine(id="anthropic/example", input_usd_m=1, output_usd_m=2)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(PermissionError):
        connect(engine, fixture)
    with pytest.raises(ValueError, match="ANTHROPIC_API_KEY"):
        connect(engine, fixture, allow_live=True)
    assert Limits(context=64, output=64, calls=1).estimate(engine) == pytest.approx(1152 / 1e6)


@pytest.mark.live
@pytest.mark.asyncio
async def test_opt_in_smoke():
    if not os.getenv("LAB_LIVE_MODEL") or not os.getenv("LAB_SMOKE_USD"):
        pytest.skip("requires explicit engine JSON and spending ceiling")
    engine = Engine.model_validate_json(os.environ["LAB_LIVE_MODEL"])
    limit = Limits(context=64, calls=1, output=48)
    assert (
        engine.provider != "mockllm"
        and limit.estimate(engine) <= float(os.environ["LAB_SMOKE_USD"]) <= 0.05
    )
    session = Session(engine, limit, connect(engine, fixture, allow_live=True), 42)
    answer = await session.ask("Select left.", [], ["left", "right"])
    assert answer.answer == "left" and len(session.calls) == 1


@pytest.mark.asyncio
async def test_empty_duplicate_and_cache_usage():
    from inspect_ai.model import ModelUsage

    cached = ModelOutput.from_content("mockllm/test", '{"answer":"left"}')
    cached.usage = ModelUsage(
        input_tokens=6,
        output_tokens=3,
        total_tokens=19,
        input_tokens_cache_read=8,
        input_tokens_cache_write=2,
    )
    model = get_model(
        "mockllm/test",
        custom_outputs=[
            ModelOutput(model="mockllm/test", choices=[]),
            ModelOutput.from_content("mockllm/test", '{"answer":"invalid","answer":"left"}'),
            cached,
        ],
        memoize=False,
    )
    session = Session(
        Engine(id="openai/test", input_usd_m=1, output_usd_m=2), Limits(), model, 7
    )
    for _ in range(2):
        with pytest.raises(Halt):
            await session.ask("turn", [], ["left"])
    assert (await session.ask("turn", [], ["left"])).answer == "left"
    assert session.calls[-1]["estimated_usd"] == pytest.approx(22 / 1e6)


def test_provider_context_closes_on_interruption(tmp_path, monkeypatch):
    from unittest.mock import AsyncMock

    model = connect(Engine(), fixture)
    close = AsyncMock()
    monkeypatch.setattr(model.api, "aclose", close)

    async def fail(key, active):
        session = Session(Engine(), Limits(), active, 42)
        await session.ask("turn", [], ["left"])
        assert session.calls[0]["reported_model"] == "mockllm/cognitionlab"
        raise RuntimeError("interruption")

    with pytest.raises(RuntimeError, match="interruption"):
        evaluate(["one"], model, fail, tmp_path, offline=False)
    close.assert_awaited_once()
    assert not list(tmp_path.iterdir())


@pytest.mark.asyncio
async def test_invalid_reported_label_keeps_only_the_decision():
    outputs = [
        ModelOutput.from_content(label, '{"answer":"left"}')
        for label in ["https://example.invalid/private", "../foo", "nested/../private"]
    ]
    model = get_model("mockllm/fixture", custom_outputs=outputs, memoize=False)
    session = Session(Engine(), Limits(), model, 42)
    for _ in range(3):
        assert (await session.ask("turn", [], ["left"])).answer == "left"
        assert session.calls[-1]["reported_model"] is None
