"""tools/serve.py: the endpoints the home page and the editor write through."""

import json
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest
from conftest import Sandbox


def post(sandbox: Sandbox, path: str, data: object) -> tuple[int, dict]:
    request = Request(
        sandbox.url + path.lstrip("/"),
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


def library(sandbox: Sandbox) -> dict[str, dict]:
    return {entry["path"]: entry for entry in sandbox.get_json("__library")}


def test_version_and_home(sandbox: Sandbox) -> None:
    assert sandbox.get_json("__version")["app"] == "slidedeck"
    with urlopen(sandbox.url, timeout=10) as response:
        assert b"<html" in response.read().lower()


def test_library_lists_the_example(sandbox: Sandbox) -> None:
    entry = library(sandbox)["examples/getting_started"]
    assert entry["pages"] == 6
    assert "Example" in entry.get("tags", [])


def test_library_create_update_duplicate_delete(sandbox: Sandbox) -> None:
    status, answer = post(
        sandbox, "__library/new", {"name": "lifecycle", "year": "2030", "title": "Lifecycle"}
    )
    assert status == 200, answer
    path = answer["path"]
    assert path == "presentations/2030/lifecycle"
    assert (sandbox.root / path / "slides.json").is_file()
    assert path in library(sandbox)

    status, entry = post(
        sandbox, "__library", {"path": path, "tags": ["a", "a", " b "], "starred": True}
    )
    assert status == 200, entry
    assert entry["tags"] == ["a", "b"] and entry["starred"] is True

    status, answer = post(sandbox, "__library", {"path": path, "date": "tomorrow"})
    assert status == 400 and "date" in answer["error"]

    status, answer = post(sandbox, "__library/duplicate", {"path": path})
    assert status == 200 and answer["path"] == "presentations/2030/lifecycle_copie"
    assert "(copy)" in (sandbox.root / answer["path"] / "index.html").read_text()

    for target in (answer["path"], path):
        status, _ = post(sandbox, "__library/delete", {"path": target})
        assert status == 200
    assert not (sandbox.root / "presentations" / "2030").exists()


@pytest.mark.parametrize("name", ["", "Bad Name", "../escape", "a/b"])
def test_library_rejects_bad_names(sandbox: Sandbox, name: str) -> None:
    status, answer = post(sandbox, "__library/new", {"name": name})
    assert status == 400, answer


def test_editor_writes_manifest_and_scenes(sandbox: Sandbox) -> None:
    folder = sandbox.new("presentations/2030/editor_writes")
    base = "presentations/2030/editor_writes/"

    status, answer = post(sandbox, base + "__scene", {"data": {"elements": []}})
    assert status == 200, answer
    src = answer["src"]
    assert src.startswith("pages/slide-") and (folder / src).is_file()

    manifest = json.loads((folder / "slides.json").read_text())
    manifest["slides"].append(src)
    status, answer = post(sandbox, base + "__slides", manifest)
    assert status == 200, answer
    assert json.loads((folder / "slides.json").read_text())["slides"][-1] == src

    status, answer = post(sandbox, base + "__slides", {"slides": "not a list"})
    assert status == 400, answer
    assert json.loads((folder / "slides.json").read_text())["slides"][-1] == src

    status, _ = post(sandbox, base + "__scene", {"src": src, "data": None})
    assert status == 200 and not (folder / src).exists()

    status, answer = post(sandbox, base + "__scene", {"src": "../../escape.json", "data": {}})
    assert status == 400, answer
    assert not (sandbox.root / "presentations" / "escape.json").exists()


def test_feedback_roundtrip(sandbox: Sandbox) -> None:
    folder = sandbox.new("presentations/2030/feedback")
    url = "presentations/2030/feedback/__feedback"
    assert sandbox.get_json(url) == {}
    status, _ = post(sandbox, url, {"slides": {"1": {"steps": {}, "note": "hello"}}})
    assert status == 204
    assert sandbox.get_json(url)["slides"]["1"]["note"] == "hello"
    post(sandbox, url, {})
    assert not (folder / "feedback.json").exists()


def test_bibliography_payload(sandbox: Sandbox) -> None:
    keys = [entry["key"] for entry in sandbox.get_json("__bib")["entries"]]
    assert "kipf2017semi" in keys
