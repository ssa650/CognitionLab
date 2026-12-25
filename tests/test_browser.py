"""Exercise the installed CLI, real HTTP endpoints and local fixture in Chromium."""

import json
import os
import socket
import subprocess
import sys
import time
from collections.abc import Iterator
from urllib.error import URLError
from urllib.request import urlopen

import pytest
from playwright.sync_api import Browser, Page, expect, sync_playwright

pytestmark = pytest.mark.browser


@pytest.fixture(scope="module")
def server(tmp_path_factory: pytest.TempPathFactory) -> Iterator[str]:
    directory = tmp_path_factory.mktemp("workstation")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    command = [
        sys.executable,
        "-m",
        "cognitionlab",
        "serve",
        "--port",
        str(port),
        "--root",
        str(directory / "runs"),
    ]
    env = {k: v for k, v in os.environ.items() if not k.endswith(("_KEY", "_TOKEN"))}
    with (directory / "server.log").open("w+") as log:
        process = subprocess.Popen(command, stdout=log, stderr=log, env=env)
        try:
            deadline = time.monotonic() + 45
            while process.poll() is None and time.monotonic() < deadline:
                try:
                    with urlopen(url + "/api/templates", timeout=1) as response:
                        assert "templates" in json.load(response)
                    break
                except URLError:
                    time.sleep(0.1)
            else:
                log.seek(0)
                pytest.fail("Server startup failed. " + log.read()[-1500:])
            yield url
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()


@pytest.fixture(scope="module")
def browser() -> Iterator[Browser]:
    with sync_playwright() as playwright:
        instance = playwright.chromium.launch()
        try:
            yield instance
        finally:
            instance.close()


@pytest.fixture()
def page(server: str, browser: Browser) -> Iterator[Page]:
    tab = browser.new_page(viewport={"width": 1366, "height": 850})
    errors: list[str] = []
    tab.on("pageerror", lambda e: errors.append(str(e)))
    try:
        tab.goto(server)
        expect(tab.get_by_role("button", name="Start run")).to_be_enabled(timeout=15000)
        yield tab
        assert not errors
    finally:
        tab.close()


def no_overflow(page: Page) -> None:
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def export_json(page: Page, label: str, suffix: str):
    with page.expect_download() as event:
        page.get_by_role("link", name=label).click()
    download = event.value
    assert download.suggested_filename.endswith(f"-{suffix}.json")
    return json.loads(download.path().read_text())


def test_design_estimates_and_offline_guard(page: Page) -> None:
    no_overflow(page)
    expect(page.locator("#estimate")).to_contain_text("84")
    page.get_by_label("Trials per item").fill("2")
    expect(page.locator("#estimate")).to_contain_text("168")
    page.get_by_role("button", name="Conditions", exact=True).click()
    page.get_by_role("button", name="Duplicate").click()
    page.get_by_label("Condition name").fill("Retrieval")
    page.get_by_label("Episodic").check()
    page.get_by_role("button", name="Make baseline").click()
    expect(page.locator("#arm-list li").first).to_contain_text("Retrieval")
    page.get_by_role("button", name="Models & limits").click()
    page.get_by_role("combobox", name="Provider", exact=True).select_option("openai")
    page.get_by_label("Full model ID").fill("openai/unlisted")
    page.get_by_label("Input USD").fill("1")
    page.get_by_label("Output USD").fill("2")
    page.get_by_label("Maximum run spend").fill("100")
    expect(page.locator("#estimate")).not_to_contain_text("Checking limits")
    expect(page.get_by_role("button", name="Start run")).to_be_disabled()
    page.get_by_role("combobox", name="Provider", exact=True).select_option("mockllm")
    expect(page.get_by_role("button", name="Start run")).to_be_enabled()


def test_run_compare_inspect_and_download(page: Page) -> None:
    page.get_by_role("button", name="E Human choices").click()
    page.get_by_label("Random seed").fill("128")
    page.get_by_role("button", name="Start run").click()
    page.get_by_role("button", name="Stop run").click()
    resume = page.get_by_role("button", name="Resume run")
    expect(resume).to_be_visible(timeout=120000)
    expect(page.locator("#workspace .tag").first).to_have_text("Paused")
    expect(page.get_by_role("link", name="Summary")).to_have_count(0)
    resume.click()
    expect(page.get_by_role("heading", name="Condition estimates")).to_be_visible(
        timeout=180000
    )
    expect(page.get_by_role("combobox", name="Metric", exact=True)).to_have_value(
        "human_similarity"
    )
    expect(page.get_by_text("Holm p", exact=True)).to_be_visible()
    page.get_by_role("combobox", name="Metric", exact=True).select_option("accuracy")
    page.get_by_role("button", name="Inspect trials").click()
    expect(page.get_by_text("Memory & retrieval", exact=True)).to_be_visible()
    page.get_by_role("combobox", name="Condition", exact=True).select_option("Review")
    page.get_by_text("Full step record").click()
    expect(page.get_by_text("Model calls", exact=True)).to_be_visible()
    no_overflow(page)
    cfg = export_json(page, "Configuration", "config")
    rows = export_json(page, "Raw rows", "rows")
    manifest = export_json(page, "Manifest", "manifest")
    assert manifest["estimate"]["total"] == 32
    stats = export_json(page, "Summary", "summary")
    assert cfg["seed"] == 128
    assert len({r["id"] for r in rows}) == len(rows) == 32
    assert all(row["status"] == "ok" for row in rows)
    assert any(c["metric"] == "human_similarity" for c in stats["comparisons"])
    page.reload()
    page.locator("#history button").first.click()
    expect(page.get_by_role("heading", name="Condition estimates")).to_be_visible()


def test_narrow_state_inspector(page: Page) -> None:
    page.set_viewport_size({"width": 390, "height": 844})
    page.get_by_role("button", name="Open navigation").click()
    page.get_by_role("button", name="C Simulated affect").click()
    page.get_by_role("button", name="Run plan").click()
    no_overflow(page)
    page.get_by_role("button", name="Start run").click()
    expect(page.get_by_role("heading", name="Condition estimates")).to_be_visible(
        timeout=180000
    )
    no_overflow(page)
    page.get_by_role("button", name="Inspect trials").click()
    page.get_by_role("combobox", name="Condition", exact=True).select_option("Adaptive")
    expect(page.get_by_text("Simulated affect over time")).to_be_visible()
    page.get_by_role("button", name="Step 2").click()
    page.get_by_text("Control transitions").click()
    no_overflow(page)
