#!/usr/bin/env bash
# Fast checks for the whole repository. --all fails when a tool is missing (CI);
# without it a missing tool is reported and skipped.
set -euo pipefail
cd "$(dirname "$0")/.."
ALL=no; [ "${1:-}" != "--all" ] || ALL=yes
FAILED=0
SKIPPED=
fail() { echo "FAIL: $*" >&2; FAILED=1; }

shell_scripts() {
  local f
  for f in scripts/*.sh; do
    bash -n "$f" || fail "$f does not parse"
    [ -x "$f" ] || [[ "$(head -1 "$f")" == "# Source this file"* ]] || fail "$f is not executable"
  done
  if command -v shellcheck >/dev/null; then shellcheck -x scripts/*.sh demo/*/*.sh engine/tests/*.sh || fail "shellcheck"
  elif [ "$ALL" = yes ]; then fail "shellcheck is not installed"
  else SKIPPED="; shellcheck is not installed, and GitHub runs it"; fi
}

code_limits() { # lengths, unused imports, and actions and images that are not pinned
  python3 scripts/check-code.py || fail "scripts/check-code.py"
}

private_files() {
  local found
  found=$(git ls-files | grep -E '(^|/)(\.env(\..*)?|api-key|known_hosts|\.virtax-state|\.local-cluster)(/|$)|\.(pem|key)$' || true)
  [ -z "$found" ] || fail "private files are tracked: $found"
  found=$(git grep -lE 'org-[0-9a-f]{8}-[0-9a-f]{4}|BEGIN [A-Z ]*PRIVATE KEY' -- . ':!scripts/check.sh' || true)
  [ -z "$found" ] || fail "an org id or private key is in: $found"
}

doc_links() {
  local f link
  while IFS= read -r f; do
    while IFS= read -r link; do
      [ -e "$(dirname "$f")/$link" ] || fail "$f links to $link, which does not exist"
    done < <(grep -oE '\]\([^)#]+' "$f" | sed 's/^](//' | grep -vE '^[a-z]+:' || true)
  done < <(git ls-files '*.md')
}

shell_scripts; code_limits; private_files; doc_links
[ "$FAILED" = 0 ] || exit 1
echo "checks passed$SKIPPED"
