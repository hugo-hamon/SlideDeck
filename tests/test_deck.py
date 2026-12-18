"""The deck in the browser: navigation, every template, editor, presenter view, PDF, home page."""

import json

import pytest
from conftest import REPO, Sandbox, open_deck, walk
from playwright.sync_api import Page

EXAMPLE = "examples/getting_started/"
THEMES = sorted(path.stem for path in (REPO / "deck" / "themes").glob("*.css"))
OUT_OF_FRAME_JS = """() => {
  const stage = document.querySelector('.stage').getBoundingClientRect();
  const slide = [...document.querySelectorAll('.slide')].at(-1);
  return [...slide.querySelectorAll('*')]
    .filter((e) => !e.closest('defs, .katex') && getComputedStyle(e).opacity !== '0')
    .map((e) => [e, e.getBoundingClientRect()])
    .filter(([, r]) => r.width && (r.left < stage.left - 1 || r.top < stage.top - 1
      || r.right > stage.right + 1 || r.bottom > stage.bottom + 1))
    .map(([e]) => `${e.tagName} ${(e.textContent || '').trim().slice(0, 30)}`);
}"""


def test_home_page_lists_presentations(page: Page, sandbox: Sandbox) -> None:
    page.goto(sandbox.url)
    card = page.locator(".hm-card[data-path='examples/getting_started']")
    card.wait_for(timeout=15_000)
    page.wait_for_load_state("networkidle")
    page.errors.check()


def test_example_steps_render_inside_the_frame(page: Page, sandbox: Sandbox) -> None:
    info = open_deck(page, sandbox.url + EXAMPLE)
    assert info["slides"] == 6
    outside = []
    for slide in range(1, info["slides"] + 1):
        page.evaluate(f"deck.goto({slide}, 1)")
        for step in range(1, page.evaluate("deck.info().steps") + 1):
            page.evaluate(f"deck.frame({slide}, {step}, 1)")
            outside += [f"{slide}.{step} {e}" for e in page.evaluate(OUT_OF_FRAME_JS)]
    assert not outside, "elements out of frame:\n" + "\n".join(outside)
    page.errors.check()


def test_direct_link_and_keyboard_navigation(page: Page, sandbox: Sandbox) -> None:
    open_deck(page, sandbox.url + EXAMPLE + "#/2/3")
    info = page.evaluate("deck.info()")
    assert (info["slide"], info["step"]) == (2, 3)
    page.keyboard.press("ArrowRight")
    page.wait_for_timeout(100)
    info = page.evaluate("deck.info()")
    assert (info["slide"], info["step"]) == (2, 4)
    page.keyboard.press("ArrowRight")
    page.wait_for_timeout(100)
    assert page.evaluate("deck.info().slide") == 3
    page.keyboard.press("ArrowLeft")
    page.wait_for_timeout(100)
    info = page.evaluate("deck.info()")
    assert (info["slide"], info["step"]) == (2, 4)
    page.errors.check()


@pytest.mark.parametrize("theme", THEMES)
def test_new_presentation_in_each_template(page: Page, sandbox: Sandbox, theme: str) -> None:
    path = f"presentations/2031/theme_{theme}"
    folder = sandbox.new(path, theme=theme, title=f"Template {theme}")
    assert f"themes/{theme}.css" in (folder / "index.html").read_text()
    open_deck(page, f"{sandbox.url}{path}/")
    counts = walk(page)
    assert len(counts) == 3
    page.errors.check()


def test_editor_opens_on_every_slide(page: Page, sandbox: Sandbox) -> None:
    info = open_deck(page, sandbox.url + EXAMPLE)
    page.keyboard.press("i")
    page.wait_for_selector("body.ed-on", timeout=10_000)
    for slide in range(1, info["slides"] + 1):
        page.evaluate(f"deck.goto({slide}, 1)")
        page.wait_for_timeout(50)
    page.keyboard.press("Escape")
    page.errors.check()


def test_editor_saves_a_moved_element(page: Page, sandbox: Sandbox) -> None:
    """Dragging a shape of a scene slide in the editor writes the scene file."""
    folder = sandbox.new("presentations/2031/editor_drag")
    scene = folder / "pages" / "box.json"
    scene.write_text(
        '{ "elements": [ { "id": "r", "type": "rect", "x": 400, "y": 300, "w": 400, '
        '"h": 300, "fill": "blue-fill", "stroke": "blue" } ] }\n'
    )
    manifest = folder / "slides.json"
    manifest.write_text(manifest.read_text().replace('"pages/cover.js"', '"pages/box.json"'))
    open_deck(page, f"{sandbox.url}presentations/2031/editor_drag/")
    page.keyboard.press("i")
    page.wait_for_selector("body.ed-on", timeout=10_000)
    page.wait_for_timeout(800)  # the stage shrinks to make room for the editor
    # The film strip draws the same rectangle: take the largest one, on the stage.
    boxes = [e.bounding_box() for e in page.locator(".slide [data-id='r']").all()]
    assert any(boxes), "the rectangle of the scene is not drawn"
    box = max((b for b in boxes if b), key=lambda b: b["width"])
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    before = scene.read_text()
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + 60, y + 40, steps=8)
    page.mouse.up()
    # The server may still be writing the file: wait for a complete, changed scene.
    saved = None
    for _ in range(50):
        text = scene.read_text()
        try:
            saved = json.loads(text)["elements"][0] if text != before else None
        except ValueError:
            saved = None
        if saved:
            break
        page.wait_for_timeout(100)
    assert saved, "the editor did not save the moved rectangle"
    assert saved["id"] == "r" and saved["x"] > 400 and saved["y"] > 300, saved
    page.errors.check()


def test_overview_and_options_open(page: Page, sandbox: Sandbox) -> None:
    open_deck(page, sandbox.url + EXAMPLE)
    page.keyboard.press("g")
    page.wait_for_selector(".ov-card", timeout=10_000)
    assert page.locator(".ov-card").count() == 6
    page.keyboard.press("Escape")
    page.keyboard.press("o")
    page.wait_for_selector(".opt-window", state="visible", timeout=10_000)
    for tab in page.locator("[data-tab]").all():
        tab.click()
    page.keyboard.press("Escape")
    page.errors.check()


def test_presenter_view_follows_the_deck(page: Page, sandbox: Sandbox) -> None:
    open_deck(page, sandbox.url + EXAMPLE)
    with page.expect_popup(timeout=10_000) as popup:
        page.keyboard.press("s")
    presenter = popup.value
    errors = []
    presenter.on("pageerror", lambda error: errors.append(str(error)))
    presenter.wait_for_load_state("networkidle")
    assert "presenter" in presenter.url
    page.keyboard.press("ArrowRight")
    page.wait_for_timeout(300)
    assert not errors, errors
    page.errors.check()


def test_pdf_export_prepares_one_page_per_step(page: Page, sandbox: Sandbox) -> None:
    open_deck(page, sandbox.url + EXAMPLE)
    total = sum(walk(page))
    page.evaluate("deck.goto(1, 1)")
    # The print dialog cannot be driven: count the pages it would receive.
    page.evaluate(
        """() => { window.print = () => {
             window.__printed = document.querySelectorAll('.print-root .print-page').length; }; }"""
    )
    page.keyboard.press("o")
    page.click("[data-tab='export']")
    page.click("[data-format='pdf']")
    page.click("[data-pick='all']")
    page.click("[data-action='pdf']")
    page.wait_for_function("window.__printed !== undefined", timeout=30_000)
    assert page.evaluate("window.__printed") == total
    page.errors.check()
