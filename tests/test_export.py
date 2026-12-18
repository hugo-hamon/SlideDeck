"""HTML export: the downloaded file must work on its own, opened from disk without a network.

This is the case where the export button works in the app while the file it produces is
broken, which only shows when the file is opened, and sometimes only in one browser. Each
exported file is therefore opened in Chromium and in Firefox, with the network cut and any
read of another file on disk reported.
"""

import re
from pathlib import Path

import pytest
from conftest import Errors, Sandbox, open_deck, walk, watch
from playwright.sync_api import Browser, BrowserContext, Page, Playwright, Route

EXAMPLE = "examples/getting_started/"
CITED = "presentations/2026/export_cite"


def export_from_options(page: Page, out: Path, slides: str = "") -> Path:
    """Exports through the options window (key o), as a user does, and saves the file."""
    page.keyboard.press("o")
    page.click("[data-tab='export']")
    page.click("[data-format='html']")
    if slides:
        page.fill(".opt-range", slides)
    else:
        page.click("[data-pick='all']")
    with page.expect_download(timeout=120_000) as download:
        page.click("[data-action='html']")
    out.mkdir(parents=True, exist_ok=True)
    path = out / download.value.suggested_filename
    download.value.save_as(path)
    status = page.locator(".opt-status")
    assert "warn" not in (status.get_attribute("class") or ""), status.inner_text()
    return path


class Offline:
    """An exported file opened from disk, with what it tried to load from outside."""

    def __init__(self, browser: Browser, path: Path) -> None:
        self.context: BrowserContext = browser.new_context(viewport={"width": 1920, "height": 1080})
        self.blocked: list[str] = []
        self.context.route("**/*", self.guard)
        self.path = path
        self.page = self.context.new_page()
        self.errors: Errors = watch(self.page)
        self.page.goto(path.as_uri())
        self.page.wait_for_function("window.deck !== undefined", timeout=20_000)
        self.page.wait_for_load_state("load")

    def guard(self, route: Route) -> None:
        url = route.request.url
        if url.startswith(("data:", "blob:")) or url == self.path.as_uri():
            route.continue_()
        else:
            self.blocked.append(url)
            route.abort()

    def check(self) -> None:
        self.errors.check()
        assert not self.blocked, "the exported file loads other files:\n" + "\n".join(self.blocked)


@pytest.fixture(scope="module")
def exports(browser: Browser, sandbox: Sandbox, tmp_path_factory: pytest.TempPathFactory) -> dict:
    """Exports made once through the interface, with the step counts of the served decks."""
    out = tmp_path_factory.mktemp("exports")
    folder = sandbox.new(CITED, title="Export with citations")
    (folder / "pages" / "cited.js").write_text(CITED_SLIDE)
    (folder / "assets").mkdir(exist_ok=True)
    (folder / "assets" / "dot.svg").write_text(DOT_SVG)
    (folder / "pages" / "scene.json").write_text(SCENE)
    manifest = (folder / "slides.json").read_text()
    (folder / "slides.json").write_text(
        manifest.replace(
            '"pages/content.js"', '"pages/content.js", "pages/cited.js", "pages/scene.json"'
        )
    )

    context = browser.new_context(viewport={"width": 1920, "height": 1080}, accept_downloads=True)
    page = context.new_page()
    errors = watch(page)
    result: dict = {}
    for name, url, slides in (
        ("full", EXAMPLE, ""),
        ("partial", EXAMPLE, "2, 4-5"),
        ("cited", CITED + "/", ""),
    ):
        open_deck(page, sandbox.url + url)
        counts = walk(page)
        page.evaluate("deck.goto(1, 1)")
        result[name] = (export_from_options(page, out / name, slides), counts)
        errors.check()
    context.close()
    return result


@pytest.fixture(params=["chromium", "firefox"])
def any_browser(
    request: pytest.FixtureRequest, playwright: Playwright, browser: Browser
) -> Browser:
    if request.param == "chromium":
        return browser
    try:
        firefox = playwright.firefox.launch()
    except Exception as error:  # noqa: BLE001
        pytest.skip(f"Firefox missing ({error.__class__.__name__}): playwright install firefox")
    request.addfinalizer(firefox.close)
    return firefox


def test_embedded_modules_come_first(exports: dict) -> None:
    """The script that embeds the slides must run before the one that starts the deck."""
    html = exports["full"][0].read_text()
    scripts = re.findall(r'<script type="module">(.*?)</script>', html, re.S)
    assert scripts and "__DECK_MODULES__" in scripts[0], "slide modules are not embedded first"
    assert "startDeck" not in scripts[0]
    assert all("pages/" not in s.split("__DECK_MODULES__")[0] for s in scripts[1:])


def test_full_export_runs_offline(exports: dict, any_browser: Browser) -> None:
    file, counts = exports["full"]
    assert file.stat().st_size > 100_000, "the export looks too small to embed its modules"
    offline = Offline(any_browser, file)
    assert offline.page.evaluate("Boolean(window.__DECK_EXPORT__)")
    assert walk(offline.page) == counts
    offline.check()
    offline.context.close()


def test_partial_export_keeps_the_chosen_slides(exports: dict, any_browser: Browser) -> None:
    file, counts = exports["partial"]
    offline = Offline(any_browser, file)
    assert walk(offline.page) == [counts[1], counts[3], counts[4]]
    offline.check()
    offline.context.close()


def test_export_keeps_citations_and_scene_images(exports: dict, any_browser: Browser) -> None:
    file, counts = exports["cited"]
    offline = Offline(any_browser, file)
    page = offline.page
    assert walk(page) == counts
    page.evaluate("deck.frame(4, deck.info().steps, 1)")
    text = page.locator(".slide").last.inner_text()
    assert "Kipf" in text and "2017" in text, text
    assert "[?" not in text, "a citation is unknown in the export"
    page.evaluate("deck.frame(5, deck.info().steps, 1)")
    image = page.locator(".slide").last.locator("img")
    assert image.count() == 1
    assert (image.get_attribute("src") or "").startswith("data:")
    assert image.evaluate("img => img.complete && img.naturalWidth > 0")
    assert page.locator(".slide").last.locator(".katex").count() == 1
    offline.check()
    offline.context.close()


CITED_SLIDE = """import { gsap } from "gsap";
import { pause } from "deck/deck.js";
import { citet, label, references } from "deck/components.js";

export default function cited(root) {
  const note = label(root, `Graph convolutions come from ${citet("kipf2017semi")}.`, 140, 200, 36);
  const { heading, items } = references(root);
  const tl = gsap.timeline({ defaults: { ease: "expo.out" } });
  tl.from(note, { opacity: 0, duration: 0.5 });
  pause(tl);
  tl.from([heading, ...items], { opacity: 0, duration: 0.5 });
  pause(tl);
  return tl;
}
"""

DOT_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="40" height="40">'
    '<circle cx="20" cy="20" r="18" fill="#335"/></svg>'
)

SCENE = """{
  "elements": [
    { "id": "t", "type": "text", "role": "title", "html": "A scene", "step": 1 },
    { "id": "img", "type": "image", "src": "assets/dot.svg",
      "x": 200, "y": 300, "w": 200, "h": 200, "step": 2 },
    { "id": "f", "type": "tex", "tex": "e^{i\\\\pi} + 1 = 0",
      "x": 600, "y": 300, "w": 600, "h": 120, "step": 2 }
  ]
}
"""
