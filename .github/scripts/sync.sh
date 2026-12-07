#!/usr/bin/env bash
# Rebuild everything that is generated from the website and the app.
#
#   site/       the website's pages as Markdown   (from capefinn/avisible-ai-boost, main)
#   guides/     the client help guides            (from capefinn/Avisible-new-dash, main, lib/help-guides/data)
#   fi/guides/  Finnish guides, only where the app's guide JSON already has Finnish
#   README.md   the text between the AUTO markers, and site/README.md, guides/README.md
#
# It never writes to the hand-written files: README intro, brand/, products/, method/,
# meta/ (facts.json, CHANGELOG.md, llms-draft.txt), facts.md, faq.md.
#
# Usage:
#   .github/scripts/sync.sh                      fetches both source repos itself (needs gh signed in, Node 20+, Python 3)
#   SITE_DIR=/path/to/avisible-ai-boost APP_DIR=/path/to/Avisible-new-dash .github/scripts/sync.sh
#   SKIP_BUILD=1 .github/scripts/sync.sh         the website checkout is already built (.next exists)
#
# The app repo is only read.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$HERE"
WORK="${SYNC_WORK_DIR:-$HERE/_src}"      # _src/ is ignored by git
mkdir -p "$WORK"

# 1. The website checkout ---------------------------------------------------
if [ -z "${SITE_DIR:-}" ]; then
  SITE_DIR="$WORK/avisible-ai-boost"
  if [ -d "$SITE_DIR/.git" ]; then
    git -C "$SITE_DIR" fetch -q --depth 1 origin main && git -C "$SITE_DIR" checkout -q -f FETCH_HEAD
  else
    gh repo clone capefinn/avisible-ai-boost "$SITE_DIR" -- --depth 1 --branch main -q
  fi
fi
echo "website: $SITE_DIR ($(git -C "$SITE_DIR" rev-parse --short HEAD 2>/dev/null || echo 'no git'))"

# 2. Build the website, then turn its pages into Markdown (no build date, so an
#    unchanged page gives an unchanged file and no pull request) ----------------
if [ "${SKIP_BUILD:-}" != "1" ] || [ ! -f "$SITE_DIR/.next/BUILD_ID" ]; then
  ( cd "$SITE_DIR"
    [ -d node_modules ] || npm ci --no-audit --no-fund
    npx next build )
fi
# The page-to-Markdown script lives in the website once its PR is merged; until then
# (and as a fallback) the brand repo's own copy is put in the same place and run there.
if [ ! -f "$SITE_DIR/scripts/build-markdown.mjs" ]; then
  cp "$HERE/.github/scripts/site-markdown.mjs" "$SITE_DIR/scripts/build-markdown.mjs"
fi
( cd "$SITE_DIR" && node scripts/build-markdown.mjs --out "$HERE/site" --no-date )
# Each page ends with a link to the same page on avisible.co and its next step.
python3 .github/scripts/add_footers.py

# 3. The help guides ---------------------------------------------------------
if [ -n "${APP_DIR:-}" ]; then
  python3 .github/scripts/build_guides.py "$APP_DIR/lib/help-guides/data"
else
  python3 .github/scripts/build_guides.py          # reads capefinn/Avisible-new-dash main with gh api
fi

# 4. The automatic lists -----------------------------------------------------
python3 .github/scripts/update_lists.py

echo "sync done. Next: python3 .github/scripts/check.py"
