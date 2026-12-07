#!/usr/bin/env python3
"""Build the client help guides as Markdown.

Reads the guide JSON files of the Avisible app (lib/help-guides/data/*.json)
and writes one Markdown file per client guide to guides/, plus guides/README.md.

Usage:
    python3 scripts/build_guides.py /path/to/lib/help-guides/data
    python3 scripts/build_guides.py            # fetches origin/main with the GitHub CLI (gh)

Python 3, standard library only. The gh command must be signed in when you
fetch. The script never writes outside this repository.

What it leaves out (see scripts/README.md):
  1. Guides for agency homes only (switch AGENCY_ACCOUNT).
  2. Guides for staff only (a "staff" marker, or a slug with "staff").
  3. Guides on the explicit DENY_SLUGS list below.
  4. Single paragraphs that state a number of AIs, or a daily or monthly
     limit of the app (PARAGRAPH_DENY).
Pictures are skipped. A picture's caption stays as an italic line.
"""
import argparse
import base64
import json
import re
import subprocess
import sys
from pathlib import Path

REPO = "capefinn/Avisible-new-dash"
REF = "main"
DATA_DIR_IN_REPO = "lib/help-guides/data"
GROUPS_FILE_IN_REPO = "lib/saas-help-guides.ts"
APP_URL = "https://app.avisible.co"

# 1. Switches that mark a guide as not for every client.
EXCLUDE_SWITCHES = {
    "AGENCY_ACCOUNT": "agency homes only",
}

# 2. Staff-only markers (the app keeps staff articles in a separate file, so
#    none are expected in the JSON; this is a safety net).
STAFF_KEYS = ("staff", "staffOnly", "internal")

# 3. Explicit deny list: slug -> reason.
DENY_SLUGS = {
    "choose-which-ais-we-track": "about how many AIs an account tracks, a plan detail",
}

# 4. Paragraphs dropped from an included guide.
PARAGRAPH_DENY = [
    re.compile(r"\b(\d+|one|two|three|four|five)\s+AIs\b", re.I),
    re.compile(r"\b(daily|monthly|this month's)\s+limit\b", re.I),
    re.compile(r"\blimit for (drafts|pages|invitations)\b", re.I),
]


def run(cmd):
    return subprocess.run(cmd, check=True, capture_output=True, text=True).stdout


def gh_file(path):
    out = run(["gh", "api", f"repos/{REPO}/contents/{path}?ref={REF}"])
    return base64.b64decode(json.loads(out)["content"]).decode("utf-8")


def load_guides(src):
    """Return (guides, groups_source_text or None)."""
    guides = []
    groups_text = None
    if src:
        data_dir = Path(src)
        for f in sorted(data_dir.glob("*.json")):
            guides.append(json.loads(f.read_text(encoding="utf-8")))
        ts = data_dir.parent.parent / "saas-help-guides.ts"
        if ts.exists():
            groups_text = ts.read_text(encoding="utf-8")
    else:
        listing = json.loads(run(["gh", "api", f"repos/{REPO}/contents/{DATA_DIR_IN_REPO}?ref={REF}"]))
        for item in sorted(listing, key=lambda i: i["name"]):
            if item["name"].endswith(".json"):
                guides.append(json.loads(gh_file(f"{DATA_DIR_IN_REPO}/{item['name']}")))
        try:
            groups_text = gh_file(GROUPS_FILE_IN_REPO)
        except Exception:
            groups_text = None
    return guides, groups_text


def parse_groups(ts):
    """Read GUIDE_GROUPS from the app's TypeScript file: [(group, line, [(page label, [nums])])]."""
    if not ts:
        return []
    m = re.search(r"GUIDE_GROUPS[^=]*=\s*\[(.*?)\n\];", ts, re.S)
    if not m:
        return []
    body = m.group(1)
    groups = []
    for gm in re.finditer(r"name:\s*'([^']+)',\s*line:\s*'([^']+)',\s*pages:\s*\[(.*?)\],\s*\}", body, re.S):
        pages = []
        for pm in re.finditer(r"label:\s*'([^']+)'.*?guides:\s*\[([^\]]*)\]", gm.group(3), re.S):
            nums = re.findall(r"'(\d+)'", pm.group(2))
            pages.append((pm.group(1), nums))
        groups.append((gm.group(1), gm.group(2), pages))
    return groups


def decide(g):
    """Return None to include the guide, or the reason to leave it out."""
    if g.get("switch") in EXCLUDE_SWITCHES:
        return EXCLUDE_SWITCHES[g["switch"]]
    if any(g.get(k) for k in STAFF_KEYS) or "staff" in g.get("slug", ""):
        return "staff only"
    if g["slug"] in DENY_SLUGS:
        return DENY_SLUGS[g["slug"]]
    return None


def keep(p):
    return not any(r.search(p) for r in PARAGRAPH_DENY)


def paras(items):
    """Join paragraphs; consecutive list items stay one list."""
    out = []
    for p in items:
        if not keep(p):
            continue
        if p.startswith("- ") and out and out[-1].startswith("- "):
            out[-1] += "\n" + p
        else:
            out.append(p)
    return out


def media_lines(media, L=None):
    L = L or LABELS["en"]
    lines = []
    for m in media or []:
        kind = L["clip"] if m.get("kind") == "clip" else L["picture"]
        cap = m.get("caption", "").strip()
        if cap:
            lines.append(f"*{kind}: {cap}*")
    return lines


# A Finnish guide is written only when the app's "fi" object carries all of these.
FI_REQUIRED = ("title", "question", "lead", "where", "who", "steps")

LABELS = {
    "en": {
        "question": "The question this guide answers",
        "where": "Where to find it",
        "who": "Who can do this",
        "open": "Open it",
        "signin": "sign-in needed",
        "clip": "Short clip",
        "picture": "Picture",
        "example": "Example",
        "number": "The number shows",
        "know": "Good to know",
        "related": "Related guides",
        "all": "All guides",
    },
    "fi": {
        "question": "Kysymys, johon tämä ohje vastaa",
        "where": "Mistä löydät sen",
        "who": "Kuka voi tehdä tämän",
        "open": "Avaa",
        "signin": "vaatii kirjautumisen",
        "clip": "Lyhyt klippi",
        "picture": "Kuva",
        "example": "Esimerkki",
        "number": "Luku näyttää",
        "know": "Hyvä tietää",
        "related": "Liittyvät ohjeet",
        "all": "Kaikki ohjeet",
    },
}


def render(g, included_slugs, titles, lang="en"):
    L = LABELS[lang]
    out = [f"# {g['title']}", ""]
    out.append(f"*{L['question']}: {g['question']}*")
    out.append("")
    out.append(g["lead"])
    out.append("")
    out.append(f"- **{L['where']}:** {g['where']}")
    out.append(f"- **{L['who']}:** {g['who']}")
    if g.get("open"):
        o = g["open"]
        out.append(f"- **{L['open']}:** [{o['label']}]({APP_URL}{o['href']}) ({L['signin']})")
    out.append("")
    if g.get("first"):
        out += media_lines([g["first"]], L)
        out.append("")
    if g.get("columns"):
        for c in g["columns"]:
            out.append(f"### {c['name']}: {c['question']}")
            out.append("")
            out += paras(c.get("text", []))
            out.append("")
            out.append(f"{L['example']}: \"{c['example']}\"")
            out.append("")
            out.append(f"{L['number']} {c['number']}")
            out.append("")
    if g.get("words"):
        for w in g["words"]:
            if keep(w["text"]):
                out.append(f"- **{w['term']}:** {w['text']}")
        out.append("")
    n = 0
    for s in g.get("steps", []):
        ps = paras(s.get("paras", []))
        # A step heading is a step when it has text to follow; number it.
        n += 1
        out.append(f"## {n}. {s['heading']}")
        out.append("")
        for p in ps:
            out += [p, ""]
        ml = media_lines(s.get("media"), L)
        if ml:
            out += ml + [""]
    know = [k for k in g.get("know", []) if keep(k)]
    if know:
        out += [f"## {L['know']}", ""]
        out += [f"- {k}" for k in know]
        out.append("")
    if g.get("closingHeading"):
        out += [f"## {g['closingHeading']}", ""]
        for p in paras(g.get("closing", [])):
            out += [p, ""]
    rel = [s for s in g.get("related", []) if s in included_slugs]
    if rel:
        out += [f"## {L['related']}", ""]
        out += [f"- [{titles[s]}]({s}.md)" for s in rel]
        out.append("")
    out.append(f"[{L['all']}](README.md)")
    out.append("")
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("src", nargs="?", help="folder with the guide JSON files; omit to fetch origin/main with gh")
    ap.add_argument("--out", default=str(Path(__file__).resolve().parent.parent / "guides"),
                    help="output folder (default: guides/ in this repository)")
    ap.add_argument("--fi-out", default=str(Path(__file__).resolve().parent.parent / "fi" / "guides"),
                    help="output folder for Finnish guides (default: fi/guides/ in this repository)")
    args = ap.parse_args()

    guides, groups_ts = load_guides(args.src)
    if not guides:
        sys.exit("No guide files found.")
    guides.sort(key=lambda g: g["num"])

    included, excluded = [], []
    for g in guides:
        reason = decide(g)
        (excluded if reason else included).append((g, reason))

    slugs = {g["slug"] for g, _ in included}
    titles = {g["slug"]: g["title"] for g, _ in included}
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.glob("*.md"):
        old.unlink()
    for g, _ in included:
        (out_dir / f"{g['slug']}.md").write_text(render(g, slugs, titles), encoding="utf-8")

    # Index
    by_num = {g["num"]: g for g, _ in included}
    idx = [
        "# Avisible help guides",
        "",
        "These are the guides clients read inside the Avisible app. Each one shows you what to do, step by step.",
        "Some features appear in an account as they are rolled out, so a guide can describe a page your account does not show yet.",
        "",
        f"Built from the app's guides by `scripts/build_guides.py`. Included: {len(included)}.",
        "",
    ]
    groups = parse_groups(groups_ts)
    listed = set()
    if groups:
        for name, line, pages in groups:
            rows = []
            for label, nums in pages:
                for num in nums:
                    g = by_num.get(num)
                    if g:
                        rows.append(f"- [{g['title']}]({g['slug']}.md): {g['question']}")
                        listed.add(num)
            if rows:
                idx += [f"## {name}", "", line, ""] + rows + [""]
    rest = [g for g, _ in included if g["num"] not in listed]
    if rest:
        idx += ["## More guides", ""]
        idx += [f"- [{g['title']}]({g['slug']}.md): {g['question']}" for g in rest]
        idx.append("")
    (out_dir / "README.md").write_text("\n".join(idx), encoding="utf-8")

    # Finnish: only where the app's guide already carries Finnish text. A guide's "fi" object
    # holds the translated fields (title, question, lead, where, who, steps, know, ...) and
    # a guide needs every field in FI_REQUIRED to be written, so a half-translated guide is never published. No machine translation here.
    fi_dir = Path(args.fi_out)
    for old in fi_dir.glob("*.md"):
        old.unlink()
    fi_guides = [dict(g, **g["fi"]) for g, _ in included if isinstance(g.get("fi"), dict) and all(g["fi"].get(k) for k in FI_REQUIRED)]
    if fi_guides:
        fi_dir.mkdir(parents=True, exist_ok=True)
        fi_slugs = {g["slug"] for g in fi_guides}
        fi_titles = {g["slug"]: g["title"] for g in fi_guides}
        for g in fi_guides:
            (fi_dir / f"{g['slug']}.md").write_text(render(g, fi_slugs, fi_titles, "fi"), encoding="utf-8")
        rows = ["# Avisible-ohjeet", "", f"Ohjeita Avisible-sovelluksen käyttöön. Suomeksi on {len(fi_guides)} ohjetta; loput ovat englanniksi kansiossa [guides](../../guides/README.md).", ""]
        rows += [f"- [{g['title']}]({g['slug']}.md): {g['question']}" for g in sorted(fi_guides, key=lambda x: x["num"])]
        (fi_dir / "README.md").write_text("\n".join(rows) + "\n", encoding="utf-8")
        if not any(fi_dir.glob("*.md")):
            fi_dir.rmdir()
    elif fi_dir.exists() and not any(fi_dir.iterdir()):
        fi_dir.rmdir()
    print(f"Finnish guides: {len(fi_guides)}.")

    print(f"Included {len(included)} guides, left out {len(excluded)}.")
    for g, reason in excluded:
        print(f"  left out {g['num']} {g['slug']}: {reason}")


if __name__ == "__main__":
    main()
