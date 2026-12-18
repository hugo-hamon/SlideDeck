"""Shared fixtures: a sandbox copy of the repository, its server and a browser.

The tests never touch the real repository: deck/, tools/, templates/ and examples/ are copied
into a temporary folder with an empty presentations/ collection, and tools/serve.py runs from
there on a free port. Every presentation a test creates lives in that sandbox.
"""

import json
import shutil
import socket
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest
from playwright.sync_api import Browser, ConsoleMessage, Page, Playwright, sync_playwright

REPO = Path(__file__).resolve().parent.parent
COPIED = ("deck", "tools", "templates", "examples", "pyproject.toml")
IGNORED = shutil.ignore_patterns(
    "__pycache__", ".inspection", "export", "feedback.json", ".ruff_cache"
)
BIB = """@inproceedings{kipf2017semi,
  author = {Kipf, Thomas N. and Welling, Max},
  title = {Semi-Supervised Classification with Graph Convolutional Networks},
  booktitle = {International Conference on Learning Representations},
  year = {2017}
}
"""
# Marks the welcome window as seen, so that it does not cover the pages under test.
INIT_SCRIPT = "try { localStorage.setItem('deck-home-welcome', '1') } catch {}"


class Sandbox:
    """A copy of the repository served by tools/serve.py."""

    def __init__(self, root: Path, port: int) -> None:
        self.root = root
        self.port = port
        self.url = f"http://127.0.0.1:{port}/"

    def tool(self, name: str, *args: str, check: bool = True) -> subprocess.CompletedProcess:
        """Runs tools/<name>.py inside the sandbox with the test interpreter."""
        result = subprocess.run(
            [sys.executable, str(self.root / "tools" / f"{name}.py"), *args],
            cwd=self.root,
            capture_output=True,
            text=True,
            timeout=600,
        )
        if check and result.returncode != 0:
            raise AssertionError(f"{name}.py {' '.join(args)} failed:\n{result.stderr}")
        return result

    def new(self, path: str, theme: str = "paper", title: str = "Test deck") -> Path:
        """Creates a presentation from the template (tools/new.py) and returns its folder."""
        self.tool("new", path, "--title", title, "--theme", theme, "--author", "Test")
        return self.root / path

    def post(self, path: str, data: object) -> tuple[int, Any]:
        """POSTs JSON to the server and returns (status, decoded answer or {})."""
        request = Request(
            self.url + path.lstrip("/"),
            data=json.dumps(data).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urlopen(request, timeout=30) as response:
                body = response.read()
                return response.status, json.loads(body) if body else {}
        except HTTPError as error:
            body = error.read()
            try:
                return error.code, json.loads(body)
            except ValueError:
                return error.code, {}

    def meta(self, path: str) -> dict:
        """meta.json of a presentation ({} when it has none)."""
        file = self.root / path / "meta.json"
        return json.loads(file.read_text()) if file.exists() else {}

    def get_json(self, path: str) -> Any:  # noqa: ANN401
        with urlopen(self.url + path.lstrip("/"), timeout=10) as response:
            return json.loads(response.read())


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@pytest.fixture(scope="session")
def sandbox(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Sandbox]:
    root = tmp_path_factory.mktemp("slidedeck")
    for name in COPIED:
        source = REPO / name
        if source.is_dir():
            shutil.copytree(source, root / name, ignore=IGNORED)
        else:
            shutil.copy2(source, root / name)
    (root / "presentations").mkdir()
    (root / "presentations" / "references.bib").write_text(BIB)
    port = free_port()
    server = subprocess.Popen(
        [sys.executable, str(root / "tools" / "serve.py"), "--port", str(port)],
        cwd=root,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    box = Sandbox(root, port)
    deadline = time.monotonic() + 20
    while True:
        try:
            box.get_json("__version")
            break
        except OSError:
            if server.poll() is not None or time.monotonic() > deadline:
                server.kill()
                raise RuntimeError("tools/serve.py did not start") from None
            time.sleep(0.2)
    yield box
    server.terminate()
    server.wait(timeout=10)


@pytest.fixture(scope="session")
def playwright() -> Iterator[Playwright]:
    with sync_playwright() as instance:
        yield instance


@pytest.fixture(scope="session")
def browser(playwright: Playwright) -> Iterator[Browser]:
    browser = playwright.chromium.launch()
    yield browser
    browser.close()


class Errors(list):
    """Console errors and uncaught exceptions of a page."""

    def check(self) -> None:
        assert not self, "errors in the page:\n" + "\n".join(self)


def watch(page: Page) -> Errors:
    errors = Errors()

    def on_console(message: ConsoleMessage) -> None:
        if message.type == "error":
            errors.append(f"console: {message.text} ({message.location.get('url', '')})")

    page.on("console", on_console)
    page.on("pageerror", lambda error: errors.append(f"exception: {error}"))
    return errors


@pytest.fixture
def page(browser: Browser) -> Iterator[Page]:
    """A fresh 1920×1080 page, with its console errors in `page.errors`."""
    context = browser.new_context(viewport={"width": 1920, "height": 1080}, accept_downloads=True)
    context.add_init_script(INIT_SCRIPT)
    page = context.new_page()
    page.errors = watch(page)
    yield page
    context.close()


def open_deck(page: Page, url: str) -> dict:
    """Opens a presentation, waits for the engine and returns deck.info()."""
    page.goto(url)
    page.wait_for_function("window.deck !== undefined", timeout=20_000)
    page.wait_for_load_state("networkidle")
    return page.evaluate("deck.info()")


def walk(page: Page) -> list[int]:
    """Visits every step of every slide, frozen at its end, and returns the step counts."""
    counts = []
    for slide in range(1, page.evaluate("deck.info().slides") + 1):
        page.evaluate(f"deck.goto({slide}, 1)")
        steps = page.evaluate("deck.info().steps")
        assert steps >= 1, f"slide {slide} has no step"
        for step in range(1, steps + 1):
            page.evaluate(f"deck.frame({slide}, {step}, 1)")
            info = page.evaluate("deck.info()")
            assert (info["slide"], info["step"]) == (slide, step)
        counts.append(steps)
    return counts
