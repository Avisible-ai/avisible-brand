#!/usr/bin/env python3
"""Add a one-line footer to every generated page in site/ (7 Dec 2026).

The footer links to the same page on avisible.co and gives the page's main next
step, so a person who lands here is sent to the website. It is rebuilt on every
sync: an old footer (between the FOOTER markers) is removed before the new one
is written, so running this twice changes nothing. English and Finnish follow
each page's `language:` line. Only site/ is touched.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
START, END = "<!-- FOOTER:START -->", "<!-- FOOTER:END -->"
SIGNUP = "https://app.avisible.co/signup"

# Pages with no sales step: the legal texts and the machine-readable summary.
PLAIN = re.compile(r"/(fi/)?(terms|subscription-terms|privacy-policy|machine)$")

TEXT = {
    "en": {
        "copy": "This is the plain-text copy of [this page on avisible.co]({url}).",
        "plain": "If the two differ, the website is right.",
        "snapshot": "Get your Snapshot there.",
        "agency": "Agencies sign up here: [Ask for an agency account](https://www.avisible.co/waiting-list?plan=agency).",
        "trial": "Want to see how AI sees you? [Try it free for 7 days](" + SIGNUP + ").",
    },
    "fi": {
        "copy": "Tämä on tekstiversio [tästä sivusta avisible.co:ssa]({url}).",
        "plain": "Jos ne eroavat, verkkosivu on oikeassa.",
        "snapshot": "Tilaa Snapshot sieltä.",
        "agency": "Toimistot pääsevät alkuun täältä: [Pyydä toimistotili](https://www.avisible.co/fi/waiting-list?plan=agency).",
        "trial": "Haluatko nähdä, miten tekoäly näkee sinut? [Kokeile ilmaiseksi 7 päivää](" + SIGNUP + ").",
    },
}


def footer(url: str, lang: str) -> str:
    t = TEXT["fi" if lang == "fi" else "en"]
    path = re.sub(r"^https://www\.avisible\.co", "", url).rstrip("/")
    if PLAIN.search(path):
        step = t["plain"]
    elif re.search(r"/(fi/)?snapshot$", path):
        step = t["snapshot"]
    elif re.search(r"/(fi/)?agencies$", path):
        step = t["agency"]
    else:
        step = t["trial"]
    return f"{START}\n---\n\n{t['copy'].format(url=url)} {step}\n{END}\n"


def main() -> None:
    done = 0
    for p in sorted(SITE.rglob("*.md")):
        text = p.read_text(encoding="utf-8")
        url = re.search(r"^canonical:\s*(\S+)", text, re.M)
        if not url:
            continue  # site/README.md and other lists have no canonical page
        lang = re.search(r"^language:\s*(\w+)", text, re.M)
        body = re.sub(re.escape(START) + r".*?" + re.escape(END) + r"\n?", "", text, flags=re.S).rstrip("\n")
        p.write_text(body + "\n\n" + footer(url.group(1), lang.group(1) if lang else "en"), encoding="utf-8")
        done += 1
    print(f"footers: {done} pages")


if __name__ == "__main__":
    main()
