"""Command-line tools: new.py, bib.py, capture.py, gif.py, review.py, and the Python style."""

import json
import shutil
import subprocess
import sys

import pytest
from conftest import REPO, Sandbox
from PIL import Image

EXAMPLE = "examples/getting_started"


def ruff(*args: str) -> subprocess.CompletedProcess:
    command = shutil.which("ruff") or str(REPO / ".venv" / "bin" / "ruff")
    return subprocess.run([command, *args], cwd=REPO, capture_output=True, text=True, timeout=120)


@pytest.mark.skipif(
    not shutil.which("ruff") and not (REPO / ".venv" / "bin" / "ruff").exists(),
    reason="ruff is not installed",
)
def test_python_passes_ruff() -> None:
    check = ruff("check", ".")
    assert check.returncode == 0, check.stdout + check.stderr
    form = ruff("format", "--check", ".")
    assert form.returncode == 0, form.stdout + form.stderr


def test_python_tools_compile() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "compileall", "-q", "tools"],
        cwd=REPO,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_new_refuses_unknown_theme_and_existing_folder(sandbox: Sandbox) -> None:
    result = sandbox.tool("new", "presentations/2032/x", "--theme", "nope", check=False)
    assert result.returncode != 0 and "unknown theme" in result.stderr
    sandbox.new("presentations/2032/twice")
    again = sandbox.tool("new", "presentations/2032/twice", check=False)
    assert again.returncode != 0 and "already exists" in again.stderr


def test_new_fills_every_placeholder(sandbox: Sandbox) -> None:
    folder = sandbox.new("presentations/2032/filled", title='Quotes " and accents é')
    for file in folder.rglob("*"):
        if file.is_file():
            assert "{{" not in file.read_text(), f"placeholder left in {file.name}"
    json.loads((folder / "slides.json").read_text())


def test_bib_reports_known_and_unknown_keys(sandbox: Sandbox) -> None:
    folder = sandbox.new("presentations/2032/bib")
    (folder / "pages" / "cited.js").write_text(
        'import { cite } from "deck/components.js";\n'
        'export default function cited(root) { root.innerHTML = cite("kipf2017semi")'
        ' + cite("nobody2099"); }\n'
    )
    out = sandbox.tool("bib", "presentations/2032/bib").stdout
    assert "cited: kipf2017semi\n" in out
    assert "cited: nobody2099  (unknown key)" in out


def test_capture_example(sandbox: Sandbox) -> None:
    sandbox.tool("capture", EXAMPLE)
    output = sandbox.root / EXAMPLE / ".inspection"
    report = json.loads((output / "report.json").read_text())
    assert not report["console"], report["console"]
    assert len(report["steps"]) >= 6
    assert not [s for s in report["steps"] if s["out_of_frame"]]
    with Image.open(output / "storyboard.jpg") as board:
        assert board.width == 3 * 640


def test_gif_export_of_one_slide(sandbox: Sandbox) -> None:
    out = sandbox.root / "gif-out"
    sandbox.tool("gif", EXAMPLE, "--slide", "2", "--fps", "4", "--width", "640", "-o", str(out))
    with Image.open(out / "slide-02.gif") as gif:
        assert gif.size == (640, 360)
        assert gif.n_frames > 2


def test_review_summarises_feedback(sandbox: Sandbox) -> None:
    folder = sandbox.new("presentations/2032/review")
    (folder / "feedback.json").write_text(
        json.dumps(
            {
                "updated": "2026-01-01",
                "slides": {"2": {"name": "outline", "note": "Too long", "steps": {}}},
            }
        )
    )
    out = sandbox.tool("review", "presentations/2032/review").stdout
    summary = (folder / ".inspection" / "review" / "review.md").read_text()
    assert "Too long" in summary, out
    assert list((folder / ".inspection" / "review").glob("s02-*.png"))
    sandbox.tool("review", "presentations/2032/review", "--clear")
    assert not (folder / "feedback.json").exists()
