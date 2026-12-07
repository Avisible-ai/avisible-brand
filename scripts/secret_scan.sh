#!/usr/bin/env bash
# Scan the repo's content for secrets (keys, tokens, passwords) with gitleaks.
# Runs in check.yml (every pull request) and in sync.yml (every sync, before its
# pull request opens). Fails if gitleaks finds anything; findings are redacted.
# Uses the gitleaks binary if installed, otherwise the pinned Docker image.
set -euo pipefail
cd "$(dirname "$0")/.."
VERSION="v8.30.1"
PATHS=(README.md CHANGELOG.md facts.md facts.json faq.md llms-draft.txt brand products method fi guides site scripts .github)
run() {
  if command -v gitleaks >/dev/null 2>&1; then gitleaks "$@"
  else docker run --rm -v "$PWD:/repo" -w /repo "ghcr.io/gitleaks/gitleaks:$VERSION" "$@"; fi
}
status=0
for p in "${PATHS[@]}"; do
  [ -e "$p" ] || continue
  run dir "$p" --redact --no-banner --exit-code 1 || { echo "::error::gitleaks found a possible secret in $p (see above)."; status=1; }
done
[ "$status" = 0 ] && echo "secret scan: no secrets found."
exit "$status"
