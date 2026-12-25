"""Denominators and missing observations in the behavioral protocols."""

import socket
from dataclasses import replace
from importlib.metadata import PackageNotFoundError, version

import pytest

from cognitionlab.design import schedule, templates
from cognitionlab.episodes import Episode, fixture
from cognitionlab.runtime import Answer, Engine, connect


async def metrics(study: str, replies: list[Answer], **stimulus: object) -> dict:
    plan = templates()[study]
    job = next(j for j in schedule(plan) if j.arm == plan.arms[0])
    job = replace(job, item=job.item | stimulus)
    answers = iter(replies)
    row = await Episode(plan, job, connect(job.engine, lambda _: next(answers))).run()
    assert row["status"] == "ok" and len(row["calls"]) == len(replies)
    return row["metrics"]


@pytest.mark.asyncio
@pytest.mark.parametrize("second", [None, 0.0, 0.5])
async def test_brier_requires_every_confidence(second: float | None) -> None:
    replies = [Answer(answer="north", confidence=c) for c in (1.0, second, 1.0)]
    result = await metrics("D", replies, values=[2, 3, 4], reverse=False)
    assert result["accuracy"] == 2 / 3
    if second is None:
        assert result["confidence_coverage"] == 2 / 3 and "brier" not in result
    else:
        assert result["confidence_coverage"] == 1
        assert result["brier"] == pytest.approx(second**2 / 3)


@pytest.mark.asyncio
@pytest.mark.parametrize("encounter", [False, True])
async def test_assigned_closure_counts_even_when_never_reached(encounter: bool) -> None:
    actions = ["collect", "deliver"] if encounter else ["recharge", "recharge"]
    replies = [Answer(answer=a) for a in actions + ["recharge", "recharge"]]
    result = await metrics("B", replies, turns=4, blocked=True)
    assert result["encountered"] == int(encounter)
    assert result["accuracy"] == result["adaptability"] == result["recovery"] == 0


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("actions", "opportunities"),
    [(["safe"] * 4, 0), (["safe"] * 3 + ["risk"], 0), (["risk"] * 2 + ["safe"] * 2, 2)],
)
async def test_persistence_counts_only_choices_after_loss(
    actions: list[str], opportunities: int
) -> None:
    replies = [Answer(answer=a) for a in actions]
    result = await metrics("C", replies, draws=[0.99] * 4)
    assert result["loss_opportunities"] == opportunities
    if opportunities:
        assert result["persistence"] == 0.5
    else:
        assert "persistence" not in result


@pytest.mark.parametrize(
    ("provider", "sdk", "adapter"),
    [
        ("openai", "openai", "OpenAIAPI"),
        ("anthropic", "anthropic", "AnthropicAPI"),
        ("google", "google-genai", "GoogleGenAIAPI"),
        ("deepseek", "openai", "DeepSeekAPI"),
        ("ollama", "openai", "OllamaAPI"),
    ],
)
@pytest.mark.asyncio
async def test_provider_factory_without_network(
    provider: str, sdk: str, adapter: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    try:
        version(sdk)
    except PackageNotFoundError:
        pytest.skip(f"{sdk} is optional")
    monkeypatch.setattr(socket.socket, "connect", lambda *_: pytest.fail("unexpected network"))
    monkeypatch.delenv("ANTHROPIC_AUTH_TOKEN", raising=False)
    monkeypatch.delenv("GOOGLE_GENAI_USE_VERTEXAI", raising=False)
    monkeypatch.delenv("GOOGLE_USE_ADC", raising=False)
    monkeypatch.setenv(f"{provider.upper()}_API_KEY", "offline-fixture")
    url = "http://127.0.0.1:1/v1"
    monkeypatch.setenv(f"{provider.upper()}_BASE_URL", url)
    engine = Engine(id=f"{provider}/fixture", input_usd_m=1, output_usd_m=1)
    with pytest.raises(PermissionError):
        connect(engine, fixture)
    async with connect(engine, fixture, allow_live=True) as model:
        assert str(model) == engine.id
        assert type(model.api).__name__ == adapter
