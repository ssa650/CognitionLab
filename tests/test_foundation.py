from importlib.metadata import version

import pytest
from inspect_ai.model import GenerateConfig, get_model


@pytest.mark.asyncio
async def test_inspect_offline_contract():
    assert version("inspect-ai") == "0.3.298"
    model = get_model("mockllm/model", memoize=False)
    config = GenerateConfig(max_tokens=16, max_retries=0, reasoning_history="none")
    output = await model.generate("ping", config=config)
    assert output.message.text == "Default output from mockllm/model"
    assert output.usage is not None and output.usage.input_tokens > 0
