#!/usr/bin/env node
/**
 * Plain-Markdown versions of the public marketing pages, English and Finnish,
 * for AI tools. /pricing becomes /pricing.md, /fi/pricing becomes
 * /fi/pricing.md, the home page becomes /index.md and /fi/index.md.
 *
 * HOW IT STAYS IN STEP WITH THE SITE. The generator does not keep a second copy
 * of any text. It asks the built site for each page (the same server-rendered
 * HTML a crawler gets) and converts that HTML. The page list is the site's own
 * /sitemap.xml (static pages and every Insights article from the database)
 * plus the legal pages, which the sitemap leaves out because they are noindex.
 * So a new page, a new article or a changed price shows up here without anyone
 * touching this file.
 *
 * Usage:
 *   node scripts/build-markdown.mjs                      # needs `next build` first; starts the site itself; writes public/
 *   node scripts/build-markdown.mjs --out ./md-out       # write somewhere else (the brand repo does this)
 *   node scripts/build-markdown.mjs --base https://www.avisible.co --out ./md-out   # read a running site instead of starting one
 *   Flags: --no-date (leave the build date out of the header, so an unchanged page gives an unchanged file)
 *          --soft    (print problems and exit 0; used in the Vercel build so a bad run never blocks a deploy)
 *          --only /pricing,/fi/pricing   (only these paths; for testing)
 *
 * npm runs it by itself after `next build` (the "postbuild" script).
 */
import { spawn } from "node:child_process";
import { existsSync } from "node:fs";
import { mkdir, readFile, readdir, rm, writeFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import * as cheerio from "cheerio";

const ROOT = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const CANONICAL_ORIGIN = "https://www.avisible.co";
const UA = "avisible-markdown-build/1.0 (+https://www.avisible.co)";

// ── Arguments ─────────────────────────────────────────────────────
const argv = process.argv.slice(2);
const flag = (name) => argv.includes(`--${name}`);
const opt = (name) => {
  const i = argv.indexOf(`--${name}`);
  return i >= 0 ? argv[i + 1] : undefined;
};
const OUT = path.resolve(opt("out") ?? path.join(ROOT, "public"));
const BASE_ARG = opt("base");
const NO_DATE = flag("no-date");
const SOFT = flag("soft");
const ONLY = opt("only")?.split(",").map((s) => s.trim()).filter(Boolean);
const PORT = Number(process.env.MD_PORT) || 4378;

/** Pages that exist and are public, but are not in the sitemap (noindex, or not worth a sitemap line). */
const EXTRA_PATHS = ["/terms", "/subscription-terms", "/privacy-policy", "/fi/privacy-policy", "/press"];
/** Never turned into Markdown: forms, thank-you pages and tools, not content. */
const SKIP = [/^\/audit\//, /^\/insights\/admin/, /^\/waiting-list/, /^\/fi\/waiting-list/, /^\/lead-/, /^\/fi\/lead-/];

const warn = (m) => console.warn(`  ! ${m}`);

// ── The site: start `next start`, or use --base ───────────────────────
let server = null;
let serverExited = false;
const stopServer = () => {
  if (!server || serverExited) return;
  server.kill("SIGTERM");
  setTimeout(() => !serverExited && server.kill("SIGKILL"), 3000).unref();
};
process.on("exit", stopServer);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function startSite() {
  const nextBin = path.join(ROOT, "node_modules", ".bin", "next");
  if (!existsSync(nextBin)) throw new Error(`next binary not found at ${nextBin}; run npm install first.`);
  if (!existsSync(path.join(ROOT, ".next", "BUILD_ID"))) throw new Error("No .next/ build found; run `next build` first, or pass --base <url>.");
  let output = "";
  server = spawn(nextBin, ["start", "-p", String(PORT)], { cwd: ROOT, stdio: ["ignore", "pipe", "pipe"] });
  server.stdout.on("data", (d) => (output += d));
  server.stderr.on("data", (d) => (output += d));
  server.on("exit", () => (serverExited = true));
  const deadline = Date.now() + 60_000;
  while (Date.now() < deadline && !serverExited) {
    try {
      await fetch(`http://localhost:${PORT}/`, { headers: { "User-Agent": UA } });
      return `http://localhost:${PORT}`;
    } catch {
      await sleep(500);
    }
  }
  throw new Error(`The site did not start on port ${PORT}.\n${output.slice(-1500)}`);
}

async function get(base, p) {
  const res = await fetch(base + p, { headers: { "User-Agent": UA }, redirect: "manual" });
  return res;
}

// ── HTML → Markdown ──────────────────────────────────────────────
const BLOCK_SKIP = "script,style,noscript,svg,canvas,template,iframe,video,audio,source,form,input,select,textarea,nav,[role=dialog],[role=navigation],[aria-hidden=true],[hidden],[data-md-skip],[data-screen],[class^='platform_app__'],[class*=' platform_app__'],[class*='platform_reportVis__']";  // brand copy: also skips the drawn example screens, for a website without the data-md-skip markers

/** Tailwind: `hidden` with no breakpoint prefix means "never shown", `sr-only` is for screen readers (kept). */
function neverShown(el) {
  const cls = (el.attribs?.class || "").split(/\s+/);
  const style = el.attribs?.style || "";
  return cls.includes("hidden") && !cls.some((c) => /^(sm|md|lg|xl|2xl):(block|flex|grid|inline|inline-block|inline-flex|table)/.test(c)) || /display:\s*none/.test(style);
}

const clean = (s) => s.replace(/[  ]/g, " ").replace(/\s+/g, " ");

function toAbsolute(href, pagePath) {
  if (!href) return null;
  if (/^(javascript:|#)/.test(href)) return null;
  if (/^mailto:|^tel:/.test(href)) return href;
  try {
    const u = new URL(href, CANONICAL_ORIGIN + pagePath);
    if (u.hostname === "localhost") return CANONICAL_ORIGIN + u.pathname + u.search + u.hash;
    return u.toString();
  } catch {
    return null;
  }
}

function convert($, root, pagePath) {
  const out = [];
  const inline = (node) => inlineKids(node.children || []);
  function inlineKids(kids) {
    let s = "";
    let prev = null;
    for (const c of kids) {
      const piece = inlineNode(c);
      // Two elements side by side with no space between them in the HTML ("<b>€99</b><span>a month</span>")
      // read as one word once the tags are gone, so put a space between them.
      if (piece && prev && c.type === "tag" && prev.type === "tag" && !/^\s/.test(piece) && !/\s$/.test(s) && !/^[.,;:!?)\]]/.test(piece)) s += " ";
      s += piece;
      if (piece) prev = c;
      else if (c.type === "text") prev = c;
    }
    return s;
  }
  function inlineNode(n) {
    if (n.type === "text") return clean(n.data);
    if (n.type !== "tag") return "";
    const el = n;
    if ($(el).is(BLOCK_SKIP) || neverShown(el)) return "";
    switch (el.name) {
      case "br":
        return " ";
      case "strong":
      case "b": {
        const t = inline(el).trim();
        return t ? `**${t}**` : "";
      }
      case "em":
      case "i": {
        const t = inline(el).trim();
        return t ? `*${t}*` : "";
      }
      case "code":
        return "`" + inline(el).trim() + "`";
      case "a": {
        const t = inline(el).trim();
        const href = toAbsolute(el.attribs.href, pagePath);
        if (!t) return "";
        return href ? `[${t}](${href})` : t;
      }
      case "img":
        return "";
      default:
        return inline(el);
    }
  }

  const blocks = [];
  const push = (s) => {
    const t = s.replace(/[ \t]+\n/g, "\n").trim();
    if (t) blocks.push(t);
  };
  const hasBlockChild = (el) =>
    (el.children || []).some((c) => c.type === "tag" && /^(p|div|section|article|ul|ol|table|h[1-6]|blockquote|details|figure|main|aside|dl|hr|pre)$/.test(c.name));

  function walk(el, listDepth = 0) {
    for (const n of el.children || []) {
      if (n.type === "text") {
        const t = clean(n.data).trim();
        if (t) push(t);
        continue;
      }
      if (n.type !== "tag") continue;
      if ($(n).is(BLOCK_SKIP) || neverShown(n)) continue;
      const name = n.name;
      if (/^h[1-6]$/.test(name)) {
        const t = inline(n).replace(/\*\*/g, "").trim();
        if (t) push(`${"#".repeat(Number(name[1]))} ${t}`);
      } else if (name === "p") {
        push(inline(n).trim());
      } else if (name === "ul" || name === "ol") {
        push(list(n, 0));
      } else if (name === "table") {
        push(table(n));
      } else if (name === "blockquote") {
        const sub = convert($, n, pagePath);
        push(sub.split("\n").map((l) => `> ${l}`).join("\n"));
      } else if (name === "pre") {
        push("```\n" + $(n).text().trim() + "\n```");
      } else if (name === "hr") {
        push("---");
      } else if (name === "details") {
        const sum = $(n).children("summary").first();
        if (sum.length) push(`### ${inline(sum[0]).trim()}`);
        walk(n);
      } else if (name === "summary") {
        // handled by details
      } else if (name === "dl") {
        for (const c of n.children || []) {
          if (c.type !== "tag") continue;
          if (c.name === "dt") push(`**${inline(c).trim()}**`);
          else if (c.name === "dd") push(inline(c).trim());
        }
      } else if (name === "li") {
        push(`- ${inline(n).trim()}`);
      } else if (hasBlockChild(n)) {
        walk(n, listDepth);
      } else {
        push(inline(n).trim());
      }
    }
  }

  function list(el, depth) {
    const lines = [];
    let i = 0;
    for (const li of el.children || []) {
      if (li.type !== "tag" || li.name !== "li") continue;
      if ($(li).is(BLOCK_SKIP) || neverShown(li)) continue;
      i++;
      const marker = el.name === "ol" ? `${i}.` : "-";
      const pad = "  ".repeat(depth);
      // text of the item without nested lists, then the nested lists
      const nested = (li.children || []).filter((c) => c.type === "tag" && (c.name === "ul" || c.name === "ol"));
      let text = inlineKids((li.children || []).filter((c) => !nested.includes(c)));
      text = text.replace(/\s+/g, " ").trim();
      if (text) lines.push(`${pad}${marker} ${text}`);
      for (const nl of nested) lines.push(list(nl, depth + 1));
    }
    return lines.join("\n");
  }

  function table(el) {
    const rows = [];
    $(el)
      .find("tr")
      .each((_, tr) => {
        const cells = [];
        $(tr)
          .children("th,td")
          .each((__, c) => cells.push(inline(c).replace(/\|/g, "\\|").trim()));
        if (cells.length) rows.push(cells);
      });
    if (!rows.length) return "";
    const width = Math.max(...rows.map((r) => r.length));
    const pad = (r) => [...r, ...Array(width - r.length).fill("")];
    const lines = [`| ${pad(rows[0]).join(" | ")} |`, `|${" --- |".repeat(width)}`];
    for (const r of rows.slice(1)) lines.push(`| ${pad(r).join(" | ")} |`);
    return lines.join("\n");
  }

  walk(root);
  // Drop a block that repeats the one before it (marquees, mobile and desktop twins).
  const deduped = blocks.filter((b, i) => i === 0 || b !== blocks[i - 1]);
  return deduped.join("\n\n");
}

function pageToMarkdown(html, pagePath, builtOn) {
  const $ = cheerio.load(html);
  const lang = $("html").attr("lang") || (pagePath.startsWith("/fi") ? "fi" : "en");
  const title = clean($("title").first().text()).trim() || clean($("h1").first().text()).trim();
  const description = clean($('meta[name="description"]').attr("content") || "").trim();
  const canonical = $('link[rel="canonical"]').attr("href") || CANONICAL_ORIGIN + (pagePath === "/" ? "/" : pagePath);
  const root = $("main").length ? $("main").first() : $("body");
  const body = convert($, root[0], pagePath);

  const q = (s) => JSON.stringify(s);
  const head = [
    "---",
    `title: ${q(title)}`,
    ...(description ? [`description: ${q(description)}`] : []),
    `canonical: ${canonical}`,
    `language: ${lang}`,
    ...(NO_DATE ? [] : [`last_built: ${builtOn}`]),
    "source: Plain-Markdown copy of the page at the canonical address. The page is the main source; if they differ, the page is right.",
    "---",
    "",
  ].join("\n");
  return { text: `${head}\n${body.trim()}\n`, bodyLength: body.length };
}

const outputFile = (p) => {
  if (p === "/" || p === "") return "index.md";
  const clean = p.replace(/\/+$/, "");
  return (clean === "/fi" ? "fi/index" : clean.slice(1)) + ".md";
};

// ── Main ──────────────────────────────────────────────────────────
async function main() {
  const builtOn = new Date().toISOString().slice(0, 10);
  const base = BASE_ARG ? BASE_ARG.replace(/\/$/, "") : await startSite();
  console.log(`Markdown build: reading ${base}, writing ${OUT}`);

  // 1. The page list
  const sm = await get(base, "/sitemap.xml");
  if (!sm.ok) throw new Error(`/sitemap.xml answered ${sm.status}`);
  const xml = await sm.text();
  const paths = new Set();
  for (const m of xml.matchAll(/<loc>([^<]+)<\/loc>/g)) {
    try {
      const u = new URL(m[1].trim());
      paths.add(u.pathname === "/" ? "/" : u.pathname.replace(/\/$/, ""));
    } catch {}
  }
  for (const p of EXTRA_PATHS) paths.add(p);
  let list = [...paths].filter((p) => !SKIP.some((r) => r.test(p))).sort();
  if (ONLY) list = list.filter((p) => ONLY.includes(p));
  if (!list.length) throw new Error("No pages to convert.");

  // 2. Convert each page
  const written = [];
  const problems = [];
  for (const p of list) {
    const res = await get(base, p);
    if (res.status >= 300) {
      // A page the sitemap lists should answer 200; a redirect or an error is a problem, except the optional extras.
      if (EXTRA_PATHS.includes(p) && res.status === 404) continue;
      problems.push(`${p} answered ${res.status}`);
      continue;
    }
    const html = await res.text();
    const { text, bodyLength } = pageToMarkdown(html, p, builtOn);
    if (bodyLength < 200) {
      problems.push(`${p} gave only ${bodyLength} characters of text`);
      continue;
    }
    written.push([outputFile(p), text, p]);
  }

  // 3. Write. Only the files this script owns are touched: it keeps a list in .markdown-manifest.json
  //    so that a page that disappears from the site disappears from the output, and nothing else is deleted.
  const manifestPath = path.join(OUT, ".markdown-manifest.json");
  let previous = [];
  try {
    previous = JSON.parse(await readFile(manifestPath, "utf8")).files ?? [];
  } catch {}
  await mkdir(OUT, { recursive: true });
  for (const f of previous) {
    if (!written.some(([name]) => name === f)) await rm(path.join(OUT, f), { force: true });
  }
  for (const [name, text] of written) {
    const dest = path.join(OUT, name);
    await mkdir(path.dirname(dest), { recursive: true });
    await writeFile(dest, text, "utf8");
  }
  await writeFile(manifestPath, JSON.stringify({ files: written.map(([n]) => n).sort() }, null, 2) + "\n");

  console.log(`  wrote ${written.length} files (${written.filter(([n]) => n.startsWith("fi/")).length} Finnish)`);
  if (problems.length) {
    for (const p of problems) warn(p);
    if (!SOFT) throw new Error(`${problems.length} page(s) could not be converted.`);
  }
}

try {
  await main();
} catch (e) {
  console.error(`Markdown build failed: ${e.message}`);
  stopServer();
  process.exit(SOFT ? 0 : 1);
}
stopServer();
process.exit(0);
