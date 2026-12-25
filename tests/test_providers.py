"""Exercise Inspect and the optional OpenAI SDK without a provider account."""

import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from importlib.util import find_spec
from threading import Thread

import pytest

from cognitionlab.episodes import fixture
from cognitionlab.runtime import Answer, Engine, Halt, Limits, Session, connect


@pytest.mark.skipif(find_spec("openai") is None, reason="requires the providers extra")
@pytest.mark.asyncio
async def test_openai_compatible_loopback(monkeypatch: pytest.MonkeyPatch) -> None:
    engine = Engine(id="openai-api/lab/fixture", input_usd_m=2, output_usd_m=4)
    monkeypatch.delenv("LAB_API_KEY", raising=False)
    monkeypatch.delenv("LAB_BASE_URL", raising=False)
    with pytest.raises(PermissionError, match="disabled"):
        connect(engine, fixture)
    with pytest.raises(ValueError, match="LAB_API_KEY"):
        connect(engine, fixture, allow_live=True)
    monkeypatch.setenv("LAB_API_KEY", "loopback-only")
    with pytest.raises(ValueError, match="LAB_BASE_URL"):
        connect(engine, fixture, allow_live=True)

    requests: list[tuple[str, bool, dict]] = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            authorized = self.headers.get("Authorization") == "Bearer loopback-only"
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            requests.append((self.path, authorized, body))
            content = (
                '{"answer":"left","confidence":0.75}'
                if len(requests) == 1
                else '{"answer":"left","extra":"rejected-canary"}'
            )
            data = json.dumps(
                {
                    "id": "fixture-id",
                    "object": "chat.completion",
                    "created": 1,
                    "model": "fixture",
                    "choices": [
                        {
                            "index": 0,
                            "message": {"role": "assistant", "content": content},
                            "finish_reason": "stop",
                        }
                    ],
                    "usage": {"prompt_tokens": 15, "completion_tokens": 7, "total_tokens": 22},
                }
            ).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        url = f"http://127.0.0.1:{server.server_port}/v1"
        monkeypatch.setenv("LAB_BASE_URL", url)
        monkeypatch.setenv("NO_PROXY", "127.0.0.1")
        monkeypatch.setenv("no_proxy", "127.0.0.1")
        model = connect(engine, fixture, allow_live=True)
        assert model.api.base_url == url
        session = Session(engine, Limits(calls=2, output=32), model, seed=17)
        worker = Thread(target=server.serve_forever, args=(0.05,), daemon=True)
        worker.start()
        try:
            answer = await session.ask("Turn?", [], ["left", "right"])
            assert answer == Answer(answer="left", confidence=0.75)
            with pytest.raises(Halt, match="response_schema"):
                await session.ask("Turn?", [], ["left", "right"])
            with pytest.raises(Halt, match="call_limit"):
                await session.ask("Turn?", [], ["left", "right"])
        finally:
            server.shutdown()
            worker.join()

    assert len(requests) == len(session.calls) == 2
    for (path, authorized, body), call in zip(requests, session.calls, strict=True):
        assert path == "/v1/chat/completions" and authorized
        assert body["model"] == "fixture" and body["max_tokens"] == 32
        assert body["messages"] == [{"role": "user", "content": call["prompt"]}]
        assert call["usage"] == {
            "input": 15,
            "output": 7,
            "total": 22,
            "cache_read": 0,
            "cache_write": 0,
        }
        assert call["estimated_usd"] == pytest.approx(58 / 1e6)
    assert session.calls[0]["response"] == answer.model_dump()
    assert "response" not in session.calls[1]
    assert "rejected-canary" not in json.dumps(session.calls)
    assert "loopback-only" not in json.dumps(session.calls)
