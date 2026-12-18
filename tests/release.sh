#!/usr/bin/env bash
# Releases dev into main: runs the test suite, then merges dev into main without the
# dev-only paths listed in tests/DEV_ONLY (the tests themselves), and pushes main.
#
#   tests/release.sh            test, merge and push
#   tests/release.sh --no-push  test and merge, leave the push to you
#
# It also installs the pre-push hook (tests/hooks/pre-push) that refuses to push a main
# that was not made by this script or that still contains a dev-only path.
set -Eeuo pipefail

# Wrapped in a function, so that bash reads the whole script before main is checked out
# and removes this very file from the working tree.
release() {
  REPO=$(git rev-parse --show-toplevel)
  cd "$REPO"
  PUSH=1
  for arg in "$@"; do
    case "$arg" in
      --no-push) PUSH=0 ;;
      *) echo "unknown option: $arg" >&2; exit 2 ;;
    esac
  done

  mapfile -t DEV_ONLY < <(grep -v '^\s*\(#\|$\)' tests/DEV_ONLY)
  HOOKS=$(git rev-parse --git-path hooks)
  mkdir -p "$HOOKS"
  cp tests/hooks/pre-push "$HOOKS/pre-push"
  cp tests/DEV_ONLY "$(git rev-parse --git-path slidedeck-dev-only)"
  chmod +x "$HOOKS/pre-push"

  if [[ $(git branch --show-current) != dev ]]; then
    echo "Run this from the dev branch." >&2
    exit 1
  fi
  if [[ -n $(git status --porcelain) ]]; then
    echo "Commit or stash your changes first: the tests run on the committed dev." >&2
    exit 1
  fi

  PYTHON=${PYTHON:-$REPO/.venv/bin/python}
  [[ -x $PYTHON ]] || PYTHON=python3
  echo "==> Running the test suite"
  if ! "$PYTHON" -m pytest tests -q; then
    echo "Tests failed: main was not touched." >&2
    exit 1
  fi

  DEV=$(git rev-parse --short HEAD)
  echo "==> Merging dev ($DEV) into main without: ${DEV_ONLY[*]}"
  git fetch -q origin main || true
  git checkout -q main
  # Never leave main checked out after a failure.
  trap 'git merge --abort 2>/dev/null || true; git checkout -q -f dev' ERR
  if git rev-parse -q --verify origin/main >/dev/null; then
    git merge -q --ff-only origin/main
  fi

  # A dev-only path changed on dev conflicts with its deletion on main, which is expected
  # and resolved below by deleting it again. Any other conflict stops the release.
  git merge --no-ff --no-commit dev >/dev/null 2>&1 || true
  for path in "${DEV_ONLY[@]}"; do
    git rm -r -q -f --ignore-unmatch -- "$path" >/dev/null
    rm -rf -- "$path"
  done
  if [[ -n $(git diff --name-only --diff-filter=U) ]]; then
    echo "Merge conflicts outside the dev-only paths:" >&2
    git diff --name-only --diff-filter=U >&2
    false
  fi
  if git diff --cached --quiet && [[ $(git rev-parse -q --verify MERGE_HEAD) == "" ]]; then
    echo "main is already up to date with dev."
    trap - ERR
    git checkout -q dev
    return 0
  fi
  git commit -q -m "Release dev ($DEV) into main" -m "Tests passed on dev, and the dev-only paths were left out (${DEV_ONLY[*]})."
  trap - ERR

  echo "==> main is now:"
  git log --oneline -1 main
  if [[ $PUSH == 1 ]]; then
    SLIDEDECK_RELEASE=1 git push origin main
  else
    echo "Push it with: SLIDEDECK_RELEASE=1 git push origin main"
  fi
  git checkout -q dev
}

release "$@"
