# Rebuilding the help guides

The files in `guides/` are generated. Don't edit them by hand: the next build overwrites them.

## Build

You need Python 3. The script uses only the standard library.

From a folder of the guide JSON files:

```
python3 .github/scripts/build_guides.py /path/to/Avisible-new-dash/lib/help-guides/data
```

Straight from GitHub (needs the `gh` command, signed in with access to `capefinn/Avisible-new-dash`; it reads the `main` branch):

```
python3 .github/scripts/build_guides.py
```

The script clears `guides/*.md`, writes one file per guide and writes `guides/README.md`. It prints how many guides it included and which it left out, with the reason.

## What it leaves out

- **Agency-only guides.** A guide with the switch `AGENCY_ACCOUNT` is for agency homes only.
- **Staff-only guides.** A guide marked as staff only, or with "staff" in its slug. The app keeps its staff articles in a separate file that the script never reads.
- **The deny list.** `DENY_SLUGS` at the top of the script names guides to skip, with a reason.
- **Single paragraphs.** `PARAGRAPH_DENY` drops lines that state how many AIs an account tracks, or a daily or monthly limit. The rest of the guide stays.

Pictures are skipped. A picture's caption stays as an italic line.

## After a build

1. Read `git diff guides/` for anything that shouldn't be public.
2. If the list of guides changed, update the guide list in the root `README.md`.
3. Add a line to `meta/CHANGELOG.md`.

## The automatic sync

`.github/scripts/sync.sh` rebuilds everything that is generated, in one go: `site/` (the website's pages as Markdown, from `capefinn/avisible-ai-boost` main), `guides/` and `fi/guides/` (from the app's guide files), and the automatic lists (`site/README.md`, `guides/README.md` and the text between the `AUTO:START` and `AUTO:END` markers in the root `README.md`). `scripts/check.py` then fails if a banned word appears (the `BANNED_WORDS` repository secret, one word or pattern per line; locally `scripts/banned.txt`, which is never committed) or if the prices in `meta/facts.json` and `products/*.md` differ from the website's pricing, agency and Snapshot pages.

The hand-written files are never written by the sync: the root `README.md` outside the markers, `brand/`, `products/`, `method/`, `meta/facts.json`, `facts.md`, `faq.md`, `meta/CHANGELOG.md`, `llms-draft.txt`.

Run it by hand: `scripts/sync.sh && python3 .github/scripts/check.py`. Set `SITE_DIR` and `APP_DIR` to local checkouts to skip the downloads, and `SKIP_BUILD=1` if the website checkout is already built.

On GitHub, `.github/workflows/sync.yml` does this when the website's main branch changes (a `website-main-changed` event), every morning, and on request; it opens a pull request and merges it when the check has passed. It needs the secret `SOURCE_READ_TOKEN` (read-only access to the two source repositories). Finnish guides appear in `fi/guides/` only when the app's guide file carries a complete `fi` block.

## The day this repo goes public (Leandro's decision)

No link from the website to this repo while it is private: visitors would get a GitHub error page. When it goes public, add exactly two links to it: one on the press page (/press and /fi/press) and one line in public/llms.txt. Not in the main menu.
