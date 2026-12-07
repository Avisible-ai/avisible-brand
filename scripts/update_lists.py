#!/usr/bin/env python3
"""Rebuild the automatic lists. Nothing else is touched.

 - site/README.md: every page under site/, grouped, with its title.
 - README.md: the text between <!-- AUTO:START site --> and <!-- AUTO:END site -->
   (website pages) and between <!-- AUTO:START guides --> and <!-- AUTO:END guides -->
   (help guides, from guides/README.md).

Hand-written text outside the markers is never changed. Python 3, standard library only.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"

MAIN_ORDER = ["index", "pricing", "snapshot", "tracker", "agencies", "hotels", "services", "ai-visibility-services",
              "about", "contact", "faqs", "press", "machine", "not"]
LEGAL = ["terms", "subscription-terms", "privacy-policy"]


def title_of(path):
    text = path.read_text(encoding="utf-8")
    m = re.search(r'^title:\s*"(.*)"\s*$', text, re.M)
    t = json.loads('"' + m.group(1) + '"') if m else path.stem
    return re.sub(r"\s*[|·]\s*Avisible\s*$", "", t).strip()


def pages(lang):
    """{relative path without .md: title} for one language ('' = English, 'fi' = Finnish)."""
    out = {}
    base = SITE / lang if lang else SITE
    for f in sorted(base.rglob("*.md")):
        rel = f.relative_to(SITE)
        if f.name == "README.md":
            continue
        if not lang and rel.parts[0] == "fi":
            continue
        out[str(rel.with_suffix(""))] = title_of(f)
    return out


def group(pgs, lang):
    pre = f"{lang}/" if lang else ""
    g = {"Main pages": [], "Comparisons": [], "Tracker hotel lists": [], "Case studies": [], "Insights": [], "Legal": []}
    for k, t in pgs.items():
        name = k[len(pre):]
        if name in LEGAL:
            g["Legal"].append((k, t))
        elif name.startswith("vs/"):
            g["Comparisons"].append((k, t))
        elif name.startswith("tracker/"):
            g["Tracker hotel lists"].append((k, t))
        elif name.startswith("case-studies/"):
            g["Case studies"].append((k, t))
        elif name.startswith("insights/") or name == "insights":
            g["Insights"].append((k, t))
        else:
            g["Main pages"].append((k, t))
    order = {n: i for i, n in enumerate(MAIN_ORDER)}
    g["Main pages"].sort(key=lambda kt: (order.get(kt[0][len(pre):], 99), kt[0]))
    return g


def listing(pgs, lang, prefix):
    lines = []
    for name, items in group(pgs, lang).items():
        if not items:
            continue
        lines += [f"### {name}", ""]
        lines += [f"- [{t}]({prefix}{k}.md)" for k, t in items]
        lines.append("")
    return lines


def site_readme():
    en, fi = pages(""), pages("fi")
    if not en:
        sys.exit("site/ has no pages; run scripts/sync.sh first")
    out = ["# The Avisible website as Markdown", "",
           "Each file is the plain-text version of a page on [www.avisible.co](https://www.avisible.co). The page is the main source; if a file here differs, the page is right.",
           "These files are built by `scripts/sync.sh` and are overwritten on every sync. Do not edit them by hand.", "",
           f"English pages: {len(en)}. Finnish pages: {len(fi)}.", "", "## English", ""]
    out += [l.replace("### ", "### ") for l in listing(en, "", "")]
    out += ["## Suomeksi", ""] + listing(fi, "fi", "")
    (SITE / "README.md").write_text("\n".join(out).rstrip() + "\n", encoding="utf-8")
    return en, fi


def site_block(en, fi):
    main_en = [(k, t) for k, t in group(en, "")["Main pages"]]
    lines = ["The plain-text copy of the website, English and Finnish. Every page is a Markdown file; the [full list](site/README.md) has all of them.", "",
             "### Main pages", ""]
    for k, t in main_en:
        fk = f"fi/{k}" if k != "index" else "fi/index"
        if k == "ai-visibility-services":
            fk = "fi/ai-nakyvyyspalvelut"
        fi_link = f" ([suomeksi](site/{fk}.md))" if fk in fi else ""
        lines.append(f"- [{t}](site/{k}.md){fi_link}")
    g = group(en, "")
    lines += ["", f"Also: {len(g['Insights']) - 1 if g['Insights'] else 0} Insights articles ([index](site/insights.md)), "
              f"{len(g['Comparisons'])} comparison pages, {len(g['Tracker hotel lists'])} Tracker hotel lists and the legal pages. "
              f"Finnish pages: {len(fi)}, in [site/fi](site/fi/)."]
    return "\n".join(lines)


def guides_block():
    idx = (ROOT / "guides" / "README.md").read_text(encoding="utf-8")
    body = idx.split("\n")
    # drop the title and the build note; keep the groups
    start = next(i for i, l in enumerate(body) if l.startswith("## "))
    groups = "\n".join(body[start:])
    groups = re.sub(r"^## ", "### ", groups, flags=re.M)
    groups = re.sub(r"\]\(([a-z0-9-]+\.md)\)", r"](guides/\1)", groups)
    head = ("## Help guides\n\nHow to use the Avisible app, step by step. The full index is [guides/README.md](guides/README.md). "
            "The guides are built by [scripts/build_guides.py](scripts/README.md).\n\n")
    fi = ROOT / "fi" / "guides"
    if fi.exists() and any(fi.glob("*.md")):
        head += f"Some guides are also in Finnish: [fi/guides](fi/guides/README.md).\n\n"
    return head + groups.strip()


def replace_block(text, name, new):
    rx = re.compile(rf"(<!-- AUTO:START {name} -->\n).*?(\n?<!-- AUTO:END {name} -->)", re.S)
    if not rx.search(text):
        sys.exit(f"README.md has no AUTO:START/AUTO:END markers named '{name}'")
    return rx.sub(lambda m: m.group(1) + new + "\n" + m.group(2).lstrip("\n"), text)


def main():
    en, fi = site_readme()
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    readme = replace_block(readme, "site", site_block(en, fi))
    readme = replace_block(readme, "guides", guides_block())
    (ROOT / "README.md").write_text(readme, encoding="utf-8")
    print(f"lists: site/README.md ({len(en)} English, {len(fi)} Finnish pages), README.md blocks 'site' and 'guides'")


if __name__ == "__main__":
    main()
