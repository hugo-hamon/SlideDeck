"""Library folders on the server (tools/library.py through tools/serve.py).

Folders are virtual. A presentation's folder lives in its meta.json, the folders created by
the user in presentations/folders.json, and no file ever moves on the disk. Each test works
in its own year and its own top folder, since the sandbox is shared by the whole session.
"""

import json

import pytest
from conftest import Sandbox


def folders_file(sandbox: Sandbox) -> list[str]:
    file = sandbox.root / "presentations" / "folders.json"
    return json.loads(file.read_text())["folders"] if file.exists() else []


def library(sandbox: Sandbox) -> dict:
    return sandbox.get_json("__folders")


def folder_of(sandbox: Sandbox, path: str) -> str:
    return next(i["folder"] for i in library(sandbox)["items"] if i["path"] == path)


def make(sandbox: Sandbox, year: int, *names: str) -> list[str]:
    paths = [f"presentations/{year}/{name}" for name in names]
    for path in paths:
        sandbox.new(path)
    return paths


def ok(answer: tuple[int, dict]) -> dict:
    status, data = answer
    assert status == 200, data
    return data


def test_library_lists_items_and_folders(sandbox: Sandbox) -> None:
    data = library(sandbox)
    assert {"items", "folders"} <= data.keys()
    assert all("folder" in item for item in data["items"])
    # The older endpoint keeps its shape (a list), for the tools that read it.
    assert isinstance(sandbox.get_json("__library"), list)


def test_move_into_a_new_nested_folder(sandbox: Sandbox) -> None:
    a, b = make(sandbox, 2041, "move_a", "move_b")
    data = ok(sandbox.post("__library/move", {"paths": [a, b], "folder": " Move / Deep / Er "}))
    assert sandbox.meta(a)["folder"] == "Move/Deep/Er"
    assert folder_of(sandbox, b) == "Move/Deep/Er"
    # Every parent is listed, and the files did not move.
    assert {"Move", "Move/Deep", "Move/Deep/Er"} <= set(data["folders"])
    assert (sandbox.root / a / "index.html").is_file()

    ok(sandbox.post("__library/move", {"paths": [a], "folder": ""}))
    assert sandbox.meta(a)["folder"] == ""
    # The folder stays, even once emptied.
    ok(sandbox.post("__library/move", {"paths": [b], "folder": ""}))
    assert "Move/Deep/Er" in library(sandbox)["folders"]


def test_move_refuses_unknown_presentations(sandbox: Sandbox) -> None:
    (a,) = make(sandbox, 2041, "move_unknown")
    status, _ = sandbox.post("__library/move", {"paths": [a, "presentations/1999/nope"]})
    assert status == 400
    status, _ = sandbox.post("__library/move", {"paths": [], "folder": "X"})
    assert status == 400
    assert sandbox.meta(a).get("folder", "") == ""


def test_update_and_create_set_the_folder(sandbox: Sandbox) -> None:
    (a,) = make(sandbox, 2041, "update_folder")
    ok(sandbox.post("__library", {"path": a, "folder": "Upd/Sub"}))
    assert sandbox.meta(a)["folder"] == "Upd/Sub"

    data = ok(
        sandbox.post("__library/new", {"name": "created_in", "year": "2041", "folder": "Upd/Sub"})
    )
    assert sandbox.meta(data["path"])["folder"] == "Upd/Sub"

    copy = ok(sandbox.post("__library/duplicate", {"path": a}))["path"]
    assert sandbox.meta(copy)["folder"] == "Upd/Sub"


def test_empty_folders_are_kept(sandbox: Sandbox) -> None:
    data = ok(sandbox.post("__library/folder-new", {"folder": "Empty/Inner"}))
    assert {"Empty", "Empty/Inner"} <= set(data["folders"])
    assert "Empty/Inner" in folders_file(sandbox)
    status, answer = sandbox.post("__library/folder-new", {"folder": "Empty/Inner"})
    assert status == 400 and "exists" in answer["error"]


@pytest.mark.parametrize("name", ["", "/", "a//b", "a/../b", ".", "x" * 81, "a/ /b"])
def test_invalid_folder_names_are_refused(sandbox: Sandbox, name: str) -> None:
    status, _ = sandbox.post("__library/folder-new", {"folder": name})
    assert status == 400


def test_rename_carries_subfolders_and_presentations(sandbox: Sandbox) -> None:
    top, sub = make(sandbox, 2042, "ren_top", "ren_sub")
    ok(sandbox.post("__library/move", {"paths": [top], "folder": "Ren"}))
    ok(sandbox.post("__library/move", {"paths": [sub], "folder": "Ren/Sub"}))
    ok(sandbox.post("__library/folder-new", {"folder": "Ren/Empty"}))

    data = ok(sandbox.post("__library/folder-rename", {"folder": "Ren", "to": "Other/Renamed"}))
    assert sandbox.meta(top)["folder"] == "Other/Renamed"
    assert sandbox.meta(sub)["folder"] == "Other/Renamed/Sub"
    assert "Other/Renamed/Empty" in data["folders"]
    assert not [f for f in data["folders"] if f == "Ren" or f.startswith("Ren/")]


def test_rename_refusals(sandbox: Sandbox) -> None:
    ok(sandbox.post("__library/folder-new", {"folder": "Ref/A/B"}))
    ok(sandbox.post("__library/folder-new", {"folder": "Ref/C"}))
    for change, word in (
        ({"folder": "Ref/A", "to": "Ref/A/B/A"}, "itself"),
        ({"folder": "Ref/A", "to": "Ref/C"}, "exists"),
        ({"folder": "Ref/Nope", "to": "Ref/D"}, "no folder"),
    ):
        status, answer = sandbox.post("__library/folder-rename", change)
        assert status == 400 and word in answer["error"], answer
    assert "Ref/A/B" in library(sandbox)["folders"]


def test_delete_lifts_the_content_into_the_parent(sandbox: Sandbox) -> None:
    direct, deep = make(sandbox, 2043, "del_direct", "del_deep")
    ok(sandbox.post("__library/move", {"paths": [direct], "folder": "Del/Gone"}))
    ok(sandbox.post("__library/move", {"paths": [deep], "folder": "Del/Gone/Kept"}))
    ok(sandbox.post("__library/folder-new", {"folder": "Del/Gone/Empty"}))

    data = ok(sandbox.post("__library/folder-delete", {"folder": "Del/Gone"}))
    assert sandbox.meta(direct)["folder"] == "Del"
    assert sandbox.meta(deep)["folder"] == "Del/Kept"
    assert {"Del/Kept", "Del/Empty"} <= set(data["folders"])
    assert "Del/Gone" not in data["folders"]
    # Nothing was deleted on the disk.
    assert (sandbox.root / direct / "index.html").is_file()
    assert (sandbox.root / deep / "index.html").is_file()


def test_delete_a_top_folder_unfiles_its_presentations(sandbox: Sandbox) -> None:
    (a,) = make(sandbox, 2043, "del_top")
    ok(sandbox.post("__library/move", {"paths": [a], "folder": "DelTop"}))
    ok(sandbox.post("__library/folder-delete", {"folder": "DelTop"}))
    assert sandbox.meta(a)["folder"] == ""
