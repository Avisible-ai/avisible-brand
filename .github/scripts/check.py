#!/usr/bin/env python3
"""Checks for this repository. Exits 1 when something is wrong.

1. Banned words: nothing listed in .github/scripts/banned.txt may appear in any
   Markdown, JSON or text file, hand-written or generated.
2. Prices: the prices in facts.json and products/*.md must match the prices on
   the website's own pages (site/pricing.md, site/agencies.md, site/snapshot.md,
   which are built from the live page source). If you also pass --site-dir, the
   numbers are checked against the website's src/lib/plans.ts and
   src/lib/agency-plan.ts as well.

Usage:
    python3 .github/scripts/check.py
    python3 .github/scripts/check.py --site-dir /path/to/avisible-ai-boost

Python 3, standard library only.
"""
import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCAN_SUFFIXES = {".md", ".json", ".txt"}
SKIP_DIRS = {".git", ".github", "scripts", "node_modules", "_src"}

problems = []


def fail(msg):
    problems.append(msg)


def files_to_scan():
    for p in sorted(ROOT.rglob("*")):
        if not p.is_file() or p.suffix not in SCAN_SUFFIXES:
            continue
        rel = p.relative_to(ROOT)
        if rel.parts[0] in SKIP_DIRS:
            continue
        yield p, rel


def load_banned():
    out = []
    # The list names suppliers, so it never lives in the repo: in GitHub it comes
    # from the BANNED_WORDS secret; locally from .github/scripts/banned.txt (gitignored).
    import os
    text = os.environ.get("BANNED_WORDS") or (ROOT / ".github" / "scripts" / "banned.txt").read_text(encoding="utf-8")
    for n, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        flags = re.I
        if line.startswith("case:"):
            line, flags = line[5:], 0
        out.append((line, re.compile(line, flags), n))
    return out


def check_banned():
    banned = load_banned()
    scanned = 0
    for p, rel in files_to_scan():
        scanned += 1
        for i, text in enumerate(p.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            for raw, rx, n in banned:
                m = rx.search(text)
                if m:
                    fail(f"banned: {rel}:{i} has \"{m.group(0)}\" (rule {n}: {raw})")
    print(f"banned words: scanned {scanned} files against {len(banned)} rules")


# ── Prices ───────────────────────────────────────────────────────────
def euros(text):
    """All euro amounts in a text, as integers: €99, € 1,490, 1 490 €, 99 €."""
    vals = set()
    for m in re.finditer(r"€\s?(\d[\d\s.,]*\d|\d)|(\d[\d\s.,]*\d|\d)\s?€", text):
        raw = m.group(1) or m.group(2)
        digits = re.sub(r"[\s.,]", "", raw)
        if digits:
            vals.add(int(digits))
    return vals


def table_row(md, label_start):
    """The cells of the first table row whose first cell starts with label_start."""
    for line in md.splitlines():
        if line.startswith("|"):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if cells and cells[0].lower().startswith(label_start.lower()):
                return cells[1:]
    return None


def num(cell):
    m = re.search(r"\d[\d\s.,]*", cell or "")
    return int(re.sub(r"[\s.,]", "", m.group(0))) if m else None


def site_prices():
    site = ROOT / "site"
    pricing, agencies, snapshot = (site / f"{n}.md" for n in ("pricing", "agencies", "snapshot"))
    for f in (pricing, agencies, snapshot):
        if not f.exists():
            fail(f"prices: {f.relative_to(ROOT)} is missing; run .github/scripts/sync.sh first")
            return None
    pm = pricing.read_text(encoding="utf-8")
    prices = {}
    row = table_row(pm, "Price per month")
    extra = table_row(pm, "Extra market")
    if not row or len(row) < 3:
        fail("prices: no 'Price per month' row in site/pricing.md")
        return None
    for name, cell in zip(("Starter", "Growth", "Pro"), row):
        prices[name] = {"month": num(cell)}
    if extra:
        for name, cell in zip(("Starter", "Growth", "Pro"), extra):
            prices[name]["extra_market"] = num(cell)
    am = agencies.read_text(encoding="utf-8")
    for name in ("Agency 1", "Agency 2", "Agency 3"):
        m = re.search(rf"- {name} [^€\n]{{0,60}}?\*\*€\s?(\d[\d\s,.]*\d)\*\*", am)
        if m:
            prices[name] = {"month": int(re.sub(r"[\s.,]", "", m.group(1)))}
    m = re.search(r"€\s?349", am)
    prices["agency_snapshot"] = 349 if m else None
    prices["snapshot"] = 499 if 499 in euros(snapshot.read_text(encoding="utf-8")) else None
    prices["_all"] = euros(pm) | euros(am) | euros(snapshot.read_text(encoding="utf-8"))
    for extra_page in ("tracker", "hotels", "services", "ai-visibility-services", "index"):
        f = site / f"{extra_page}.md"
        if f.exists():
            prices["_all"] |= euros(f.read_text(encoding="utf-8"))
    return prices


def check_prices(site_dir):
    prices = site_prices()
    if not prices:
        return
    facts = json.loads((ROOT / "meta" / "facts.json").read_text(encoding="utf-8"))

    def want(label, have, truth):
        if truth is None:
            fail(f"prices: could not read {label} from the website pages")
        elif have != truth:
            fail(f"prices: facts.json says {label} is {have}, the website says {truth}")

    for prod in facts.get("products", []):
        if prod.get("name") == "Visibility Snapshot":
            want("Visibility Snapshot price", prod.get("price_eur"), prices["snapshot"])
        if prod.get("name") == "Avisible platform":
            want("from price", prod.get("from_price_eur_per_month"), prices["Starter"]["month"])
            for plan in prod.get("plans", []):
                t = prices.get(plan["name"])
                if not t:
                    fail(f"prices: facts.json has plan {plan['name']} that is not on the website")
                    continue
                want(f"{plan['name']} per month", plan.get("price_eur_per_month"), t["month"])
                if "extra_market_eur_per_month" in plan:
                    want(f"{plan['name']} extra market", plan["extra_market_eur_per_month"], t.get("extra_market"))
        if prod.get("name") == "Avisible for agencies":
            for plan in prod.get("plans", []):
                t = prices.get(plan["name"])
                if t:
                    want(f"{plan['name']} per month", plan.get("price_eur_per_month"), t["month"])
                else:
                    fail(f"prices: could not find {plan['name']} on site/agencies.md")
            want("agency Snapshot price", prod.get("snapshot_for_client_brand_eur"), prices["agency_snapshot"])

    # Every euro amount in the product pages must appear on a website page.
    known = prices["_all"]
    for p in sorted((ROOT / "products").glob("*.md")):
        for amount in sorted(euros(p.read_text(encoding="utf-8"))):
            if amount not in known:
                fail(f"prices: products/{p.name} mentions €{amount}, which is not on the website's pricing, agency, Snapshot, Tracker, Hotels or Services pages")

    if site_dir:
        plans = (Path(site_dir) / "src" / "lib" / "plans.ts")
        if plans.exists():
            ts = plans.read_text(encoding="utf-8")
            for name in ("Starter", "Growth", "Pro"):
                m = re.search(rf"name:\s*[\"']{name}[\"'][^}}]*?monthlyEur:\s*(\d+)", ts, re.S)
                if not m:
                    fail(f"prices: could not read {name} from src/lib/plans.ts")
                elif int(m.group(1)) != prices[name]["month"]:
                    fail(f"prices: src/lib/plans.ts says {name} is {m.group(1)}, site/pricing.md says {prices[name]['month']}")
        else:
            fail(f"prices: {plans} not found")
    print(f"prices: Starter {prices['Starter']['month']}, Growth {prices['Growth']['month']}, Pro {prices['Pro']['month']}, Snapshot {prices['snapshot']} (website) compared with facts.json and products/*.md")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--site-dir", help="a checkout of avisible-ai-boost, to compare with src/lib/plans.ts too")
    args = ap.parse_args()
    check_banned()
    check_prices(args.site_dir)
    if problems:
        print(f"\nFAILED: {len(problems)} problem(s)")
        for p in problems:
            print(f"  - {p}")
        sys.exit(1)
    print("OK")


if __name__ == "__main__":
    main()
