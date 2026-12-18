# Tests (dev branch only)

This folder exists on `dev` only. `tests/release.sh` runs it before every release and leaves
it out of `main`, so that users who clone `main` get the tool without the test suite.

## Running the tests

```bash
.venv/bin/pip install -r tests/requirements.txt
.venv/bin/python -m playwright install chromium firefox
.venv/bin/python -m pytest tests            # a little over a minute
.venv/bin/python -m pytest tests -k export  # a single topic
```

The tests never touch your files. They copy `deck/`, `tools/`, `templates/` and `examples/`
into a temporary folder with an empty `presentations/` collection, start `tools/serve.py`
there on a free port, and drive it with Playwright. They need the network, for the CDN that
serves GSAP, KaTeX and the fonts.

| File | What it checks |
| --- | --- |
| `test_export.py` | The HTML export, made through the options window, then **opened from disk in Chromium and Firefox with the network cut**. Every step must play, with citations, scene images and formulas, and the file must not load anything next to it. |
| `test_deck.py` | Home page, every step of the example inside the frame, direct links and keys, a new presentation in each of the twelve templates, the editor (open, drag a shape, saved scene), overview, options, presenter window, PDF pages. |
| `test_server.py` | The endpoints of `tools/serve.py` used by the home page and the editor, including the refusal of bad names and paths. |
| `test_folders_server.py` | Library folders on the server. Moves, nested and empty folders, renaming and deleting with their content, refused names, and no file ever moving on the disk. |
| `test_folders_ui.py` | Folders on the home page. Drag and drop onto the side bar, a tile, the folder path or the folder header, then undo. Also "Move to…" with a new folder, multiple selection, recursive search, tags combined within a folder, the folder menu, a new presentation filed in the open folder, and the side bar staying in view. |
| `test_tools.py` | `ruff`, `new.py`, `bib.py`, `capture.py`, `gif.py` and `review.py`. |

Each browser test also fails on any error in the console or uncaught exception.

## Releasing dev into main

```bash
git checkout dev
tests/release.sh            # tests, merge into main without tests/, push main
tests/release.sh --no-push  # same, but leaves the push to you
```

The script refuses to run with uncommitted changes, stops without touching `main` if a test
fails, then merges `dev` into `main` with `--no-ff`, removes the paths listed in
`tests/DEV_ONLY` from the merge and pushes `main`. It also installs a `pre-push` hook that
refuses any push of `main` made outside the script or containing `tests/`
(`git push --no-verify` bypasses it in an emergency).

Two rules keep this working.

- **Never merge `main` back into `dev`** (no `git pull origin main` on dev). The release
  commits of `main` delete `tests/`, and the merge would delete it on `dev` too.
- **Do not merge dev into main with a GitHub pull request**, which would bring `tests/`
  along. Use the script.

The workflow `.github/workflows/tests.yml` runs the same suite on GitHub at every push to
`dev`, and stays on `dev` too.

## Adding a test

A regression worth a test is one a user would hit. Reproduce it in the sandbox (the
`sandbox` fixture creates presentations with `sandbox.new(...)`), check the result the user
sees rather than the code path, and make sure the test fails on the broken version before
the fix. The `page` fixture records console errors, so end with `page.errors.check()`.
