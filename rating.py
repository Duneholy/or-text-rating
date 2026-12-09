#!/usr/bin/env python3
"""Create a fresh OpenRouter text-model ranking with an offline cost calculator."""

import argparse
import gzip
from http.client import HTTPException
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from html import escape, unescape
import json
from pathlib import Path
import re
import sys
from time import sleep, time
from urllib.error import HTTPError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

BASE = "https://openrouter.ai"
CATALOG = BASE + "/api/frontend/v1/public/catalog/models/find"
PREFERRED = {
    "deepseek-flash": "deepseek/deepseek-v4.1-flash-1017",
    "openai-sol": "openai/gpt-6.2-sol",
}

BENCHMARKS = {
    "Intelligence Index": "intelligence_index",
    "HLE-Diamond": "hle_diamond_pct",
    "AutomationBench-AA": "automationbench_aa_pct",
    "AA-Omniscience Accuracy": "omniscience_accuracy_pct",
    "AA-Omniscience Non-Hallucination Rate": "omniscience_non_hallucination_pct",
}



def fetch(url):
    request = Request(url, headers={"User-Agent": "OR-Rating/1.3.1", "Accept-Encoding": "gzip"})
    for delay, timeout in ((0, 10), (1, 15), (3, 20)):
        sleep(delay)
        try:
            with urlopen(request, timeout=timeout) as response:
                payload = response.read()
                if response.headers.get("Content-Encoding", "").lower() == "gzip":
                    payload = gzip.decompress(payload)
                return payload.decode("utf-8")
        except HTTPError as error:
            if error.code not in {408, 425, 429, 500, 502, 503, 504} or delay == 3:
                raise
            retry_after = error.headers.get("Retry-After", "")
            if retry_after.isdigit():
                sleep(min(int(retry_after), 10))
        except (OSError, EOFError, HTTPException, UnicodeError):
            if delay == 3:
                raise


def read_benchmark_cache(path):
    try:
        entries = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(entries, dict):
        return {}
    cutoff = time() - 14 * 86400
    return {
        slug: entry for slug, entry in entries.items()
        if isinstance(entry, dict)
        and isinstance(entry.get("time"), (float, int))
        and entry["time"] >= cutoff
        and isinstance(entry.get("scores"), dict)
        and entry["scores"]
    }


def group_key(model):
    slug = model["slug"]
    if re.fullmatch(r"~?deepseek/deepseek-(?:v4(?:\.\d+)?-flash(?:-\d+)?|flash-latest)", slug):
        return "deepseek-flash"
    if re.fullmatch(r"openai/gpt-\d+(?:\.\d+)?-sol", slug):
        return "openai-sol"
    return model.get("model_version_group_id") or slug.split(":")[0]


def model_slug(model):
    slug = model["slug"]
    if model["endpoint"].get("variant") == "free" and ":" not in slug:
        return slug + ":free"
    return slug


def clean(html):
    return " ".join(unescape(re.sub(r"<[^>]*>", "", html)).split())


def benchmark_pair(html):
    scores = {}
    for row in re.findall(r"<tr\b[^>]*>(.*?)</tr>", html, re.S):
        cells = [clean(cell) for cell in re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)]
        if len(cells) != 3 or cells[0] != "Artificial Analysis":
            continue
        name, value = cells[1:]
        if not re.fullmatch(r"\d+(?:\.\d+)?%?", value):
            continue
        for metric in BENCHMARKS:
            if name == metric or name.endswith(" " + metric):
                variant = name[:-len(metric)].rstrip()
                scores.setdefault(variant, {})[metric] = float(value.rstrip("%"))
                break

    def priority(item):
        variant, metrics = item
        return (metrics.get("Intelligence Index", -1), len(metrics),
                metrics.get("HLE-Diamond", -1), variant)

    return max(scores.items(), key=priority, default=("", {}))


def card(model, benchmark_cache):
    slug = model_slug(model)
    url = BASE + "/" + quote(slug, safe="/:~")
    pricing = model["endpoint"].get("pricing") or {}

    def from_catalog(kind):
        value = pricing.get(kind)
        return format((Decimal(value) * 1_000_000).normalize(), "f") if value is not None else None

    input_price, output_price = from_catalog("prompt"), from_catalog("completion")
    variant, scores, cached_from = "", {}, None
    try:
        # The card embeds its benchmark table in the server-rendered HTML.
        html = fetch(url)
        variant, scores = benchmark_pair(html)
        visible = clean(html.split("self.__next_f.push", 1)[0].replace("</div>", "</div> "))
        match = re.search(r"In / out price\s+\$([\d.,]+)\s*/\s*\$([\d.,]+)\s*per 1M", visible)
        if match:
            input_price, output_price = (value.replace(",", "") for value in match.groups())
    except (OSError, EOFError, HTTPException, UnicodeError) as error:
        print(f"Warning: {slug} card unavailable after retries: {error}. Using catalog prices.", file=sys.stderr)

    if not scores and slug in benchmark_cache:
        cached = benchmark_cache[slug]
        variant = cached.get("variant") or ""
        scores = cached["scores"]
        cached_from = datetime.fromtimestamp(cached["time"], timezone.utc).date().isoformat()

    return {
        "name": model.get("short_name") or model["name"],
        "slug": slug,
        "url": url,
        "input_usd_per_million": input_price,
        "output_usd_per_million": output_price,
        **{field: scores.get(metric) for metric, field in BENCHMARKS.items()},
        "benchmark_variant": variant or None,
        "benchmarks_cached_from": cached_from,
    }


def is_paid_text_model(model):
    endpoint = model.get("endpoint")
    if "text" not in model["output_modalities"] or not endpoint:
        return False
    if endpoint.get("is_free") or model_slug(model).endswith(":free"):
        return False
    pricing = endpoint.get("pricing") or {}
    return any(Decimal(pricing.get(kind) or "0") > 0 for kind in ("prompt", "completion"))


def select_rows(models, limit, progress=None, benchmark_cache=None):
    benchmark_cache = benchmark_cache or {}
    models = [model for model in models if is_paid_text_model(model)]
    groups = {}
    for model in models:
        key = group_key(model)
        if key not in groups and len(groups) == limit:
            break
        groups.setdefault(key, []).append(model)

    candidates = []
    for key, group in groups.items():
        preferred = next((model for model in models if model["slug"] == PREFERRED.get(key)), None)
        candidates.append([preferred] if preferred else group)

    with ThreadPoolExecutor(max_workers=4) as pool:
        cards = pool.map(lambda model: card(model, benchmark_cache), (model for group in candidates for model in group))
        rows = []
        for number, group in enumerate(candidates, 1):
            pairs = [(next(cards), model) for model in group]

            def priority(pair):
                row, model = pair
                coverage = sum(row[field] is not None for field in ("intelligence_index", "hle_diamond_pct"))
                return coverage, model.get("created_at") or ""

            row, _ = max(pairs, key=priority)
            rows.append(row)
            if progress and (number % 5 == 0 or number == len(candidates)):
                progress(f"Checked {number}/{len(candidates)} model groups.")

        positions = {}
        for index, model in enumerate(models):
            positions.setdefault(model_slug(model), index)
        rows.sort(key=lambda row: positions[row["slug"]])
        rows = [{"rank": rank, **row} for rank, row in enumerate(rows, 1)]
        return rows


HTML_PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>OR Rating</title>
<style>
  :root {
    color-scheme: dark;
    --base: #0b0d10;
    --surface: #11161d;
    --elevated: #161c25;
    --input: #0f141a;
    --text: #e6edf3;
    --secondary: #b3c1d1;
    --accent: #7ec8e3;
    --accent-hover: #a8dcef;
    --line: #1c2531;
    --border: #283444;
    --ui: Inter, system-ui, -apple-system, sans-serif;
    --mono: "JetBrains Mono", Menlo, Consolas, monospace;
  }
  * { box-sizing: border-box; }
  body { margin: 0; color: var(--text); font: 14px/1.5 var(--ui);
    background-color: var(--base);
    background-image:
      linear-gradient(to right, #ffffff06 1px, transparent 1px),
      linear-gradient(to bottom, #ffffff06 1px, transparent 1px);
    background-size: 32px 32px; }
  main { max-width: 1280px; margin: auto; padding: clamp(16px, 4vw, 48px) clamp(12px, 3vw, 32px); }
  h1 { margin: 0 0 8px; font-size: clamp(22px, 4vw, 28px); font-weight: 600; letter-spacing: -.02em; }
  p { color: var(--secondary); margin: 0 0 24px; }
  time { white-space: nowrap; }
  footer { margin-top: 20px; color: var(--secondary); font-size: 13px; }
  a { color: var(--accent); text-decoration: none; }
  a:hover { color: var(--accent-hover); text-decoration: underline; }
  .table-wrap { overflow: auto; border: 1px solid var(--border); border-radius: 10px;
    background: var(--surface); box-shadow: 0 6px 20px -8px #0008; }
  table { width: 100%; table-layout: fixed; border-collapse: collapse; }
  th, td { padding: 8px clamp(4px, .7vw, 9px); border-bottom: 1px solid var(--line); text-align: left;
    white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  th { background: var(--elevated); font-size: 11px; line-height: 1.3; }
  th[aria-sort] { color: var(--accent); }
  th:nth-child(1) { width: 6%; }
  th:nth-child(2) { width: 16%; }
  th:nth-child(3), th:nth-child(4) { width: 7%; }
  th:nth-child(5), th:nth-child(6) { width: 6%; }
  th:nth-child(7), th:nth-child(8) { width: 9%; }
  th:nth-child(9) { width: 11%; }
  th:nth-child(10), th:nth-child(11) { width: 8%; }
  th:nth-child(12) { width: 7%; }
  th button, td a, td output { white-space: nowrap; }
  td { font: 11px/1.35 var(--mono); }
  td:nth-child(2) { font: 500 13px/1.35 var(--ui); }
  .sr-only { position: absolute; width: 1px; height: 1px; padding: 0; overflow: hidden;
    clip-path: inset(50%); white-space: nowrap; }
  #column-tooltip { position: fixed; z-index: 1; pointer-events: none; max-width: min(280px, calc(100vw - 16px));
    padding: 7px 10px; text-align: left; font-size: 12px; line-height: 1.4;
    color: var(--text); background: var(--elevated); border: 1px solid #53677e;
    border-radius: 6px; box-shadow: 0 6px 20px -8px #000d; }
  tr:last-child td { border-bottom: 0; }
  tbody tr:hover, tbody tr:focus-within { background: var(--elevated); }
  th button { background: none; border: 0; padding: 4px 0; color: inherit;
    font: inherit; font-weight: 600; cursor: pointer; text-align: left; }
  th button::after { content: " ↕"; color: var(--secondary); }
  th[aria-sort="ascending"] button::after { content: " ↑"; color: var(--accent); }
  th[aria-sort="descending"] button::after { content: " ↓"; color: var(--accent); }
  .calculator { display: flex; flex-wrap: wrap; gap: 12px 16px; margin-bottom: 16px; }
  .calculator label { display: grid; gap: 4px; color: var(--secondary); font-size: 13px; }
  input { width: 10rem; font: 14px var(--mono); padding: 8px 10px; color: var(--text);
    background: var(--input); border-radius: 6px; border: 1px solid var(--border); }
  input::placeholder { color: var(--secondary); }
  output { color: var(--accent-hover); }
  a:focus-visible, button:focus-visible, input:focus-visible, .table-wrap:focus-visible {
    outline: 2px solid var(--accent); outline-offset: 2px; }
</style>
</head>
<body>
<main>
<h1>OpenRouter Weekly Text Model Ranking</h1>
<p>@@COUNT@@ paid models · Updated <time>@@UPDATED@@</time>. Rates are in USD per million tokens.
Enter a token count to compare costs across all models. Cached benchmark scores show their date in the tooltip.</p>
<div class="calculator" role="group" aria-label="Token counts for all models">
  <label>Input tokens
    <input id="input-tokens" type="number" min="0" max="9007199254740991" step="1" inputmode="numeric" placeholder="e.g. 50000">
  </label>
  <label>Output tokens
    <input id="output-tokens" type="number" min="0" max="9007199254740991" step="1" inputmode="numeric" placeholder="e.g. 2500">
  </label>
</div>
<div class="table-wrap" role="region" aria-label="Model ranking" tabindex="0">
<table>
<thead><tr>@@HEADERS@@</tr></thead>
<tbody>@@ROWS@@</tbody>
</table>
</div>
<footer>© 2026 <a href="https://github.com/Duneholy">Yury Mikhno</a></footer>
</main>
<div id="column-tooltip" aria-hidden="true" hidden></div>
<script>
const table = document.querySelector("table");
const body = table.tBodies[0];
const headers = [...table.tHead.rows[0].cells];
const dollars = new Intl.NumberFormat("en-US", {
  style: "currency", currency: "USD", minimumFractionDigits: 2, maximumFractionDigits: 5,
  roundingMode: "halfExpand"
});
const names = new Intl.Collator("en-US", {numeric: true, sensitivity: "base"});
let sortIndex = 0;
let direction = 1;

function compareValues(a, b, text, order) {
  if (a === "" || b === "") {
    return Number(a === "") - Number(b === "");
  }
  return order * (text ? names.compare(a, b) : Number(a) - Number(b));
}

function sortRows() {
  const rows = [...body.rows];
  rows.sort((a, b) => {
    const order = compareValues(a.cells[sortIndex].dataset.value, b.cells[sortIndex].dataset.value,
      headers[sortIndex].dataset.type === "text", direction);
    return order || Number(a.cells[0].dataset.value) - Number(b.cells[0].dataset.value);
  });
  body.append(...rows);
}

function shownDollars(value) {
  return Number(dollars.format(value).replace(/[^0-9.-]/g, ""));
}

function updateCost(cell, tokens) {
  const price = cell.dataset.price;
  const cost = Number.isSafeInteger(tokens) && tokens >= 0 && price !== ""
    ? tokens * (Number(price) / 1000000) : null;
  const shown = cost === null ? null : shownDollars(cost);
  cell.dataset.value = shown === null ? "" : String(shown);
  cell.querySelector("output").value = shown === null ? "—" : dollars.format(shown);
}

function updateSum(row) {
  const input = row.querySelector('output[for="input-tokens"]').closest("td").dataset.value;
  const output = row.querySelector('output[for="output-tokens"]').closest("td").dataset.value;
  const sum = input !== "" && output !== "" ? Number(input) + Number(output) : null;
  const shown = sum === null || !Number.isFinite(sum) ? null : shownDollars(sum);
  const cell = row.querySelector("td[data-kind=sum]");
  cell.dataset.value = shown === null ? "" : String(shown);
  cell.querySelector("output").value = shown === null ? "—" : dollars.format(shown);
}

const tooltip = document.querySelector("#column-tooltip");

function showTooltip(cell, x, y) {
  const description = headers[cell.cellIndex].querySelector(".sr-only").textContent;
  tooltip.textContent = cell.dataset.benchmarkSource
    ? description + " " + cell.dataset.benchmarkSource
    : description;
  tooltip.hidden = false;
  const {width, height} = tooltip.getBoundingClientRect();
  tooltip.style.left = Math.max(8, Math.min(x + 14, window.innerWidth - width - 8)) + "px";
  tooltip.style.top = (y + height + 18 < window.innerHeight
    ? y + 16 : Math.max(8, y - height - 12)) + "px";
}

table.addEventListener("pointermove", (event) => {
  const cell = event.target.closest("th, td");
  if (cell && event.pointerType !== "touch") showTooltip(cell, event.clientX, event.clientY);
});
table.addEventListener("pointerleave", () => { tooltip.hidden = true; });
table.addEventListener("focusin", (event) => {
  if (!event.target.matches("th button:focus-visible")) return;
  const cell = event.target.closest("th");
  const rect = event.target.getBoundingClientRect();
  showTooltip(cell, rect.left, rect.bottom);
});
table.addEventListener("focusout", () => { tooltip.hidden = true; });
document.addEventListener("scroll", () => { tooltip.hidden = true; }, true);
window.addEventListener("resize", () => { tooltip.hidden = true; });

headers.forEach((header, index) => {
  header.querySelector("button").addEventListener("click", () => {
    direction = sortIndex === index ? -direction : 1;
    headers[sortIndex].removeAttribute("aria-sort");
    sortIndex = index;
    header.setAttribute("aria-sort", direction === 1 ? "ascending" : "descending");
    sortRows();
  });
});

document.querySelectorAll(".calculator input").forEach((input) => {
  const outputs = [...body.querySelectorAll(`output[for="${input.id}"]`)];
  input.addEventListener("input", () => {
    for (const output of outputs) updateCost(output.closest("td"), input.valueAsNumber);
    for (const row of body.rows) updateSum(row);
    if (headers[sortIndex].dataset.type === "cost") sortRows();
  });
});
</script>
</body>
</html>
"""


def round_dollars(value):
    if value is None:
        return None
    amount = Decimal(str(value)).quantize(Decimal("0.00001"), rounding=ROUND_HALF_UP)
    return format(amount.normalize(), "f")


def html_page(rows):
    columns = [
        ("#rank", "number", "Position by tokens processed on OpenRouter over the last seven days, after filtering and deduplication."),
        ("Model", "text", "Model name. The link opens its OpenRouter card."),
        ("Input, $", "number", "Listed price in USD per million input tokens."),
        ("Output, $", "number", "Listed price in USD per million output tokens."),
        ("AAI", "number", "Artificial Analysis Intelligence Index. Composite score spanning reasoning, coding, science, and agent tasks."),
        ("HLE💎", "number", "HLE-Diamond. Percentage correct on challenging knowledge and reasoning questions."),
        ("AutoBench", "number", "AutomationBench-AA scores completion of simulated SaaS workflows through APIs. A guardrail violation gives zero credit for the task."),
        ("Fact accuracy", "number", "AA-Omniscience Accuracy. Percentage of factual questions answered correctly."),
        ("Non-hallucination", "number", "AA-Omniscience Non-Hallucination Rate. 100% minus the share of responses classified as hallucinations. Abstaining does not count as a hallucination."),
        ("input", "cost", "Input tokens multiplied by the listed input rate per million. Uses the regular input tariff."),
        ("output", "cost", "Output tokens multiplied by the listed output rate per million."),
        ("sum", "cost", "Input cost plus output cost for the token counts entered above."),
    ]
    headers = []
    for index, (label, kind, description) in enumerate(columns):
        sort = ' aria-sort="ascending"' if index == 0 else ""
        headers.append(
            f'<th scope="col" data-type="{kind}"{sort}>'
            f'<button type="button" aria-describedby="column-{index}">{label}</button>'
            f'<span class="sr-only" id="column-{index}">{escape(description)}</span></th>'
        )

    def numeric_cell(value, suffix="", title=""):
        if value is None:
            return '<td data-value="">—</td>'
        number = format(Decimal(str(value)).normalize(), "f")
        return f'<td data-value="{number}" data-benchmark-source="{escape(title)}">{number}{suffix}</td>'

    lines = []
    for row in rows:
        rank = row["rank"]
        name = escape(row["name"])
        url = escape(row["url"])
        cells = [numeric_cell(rank), f'<td data-value="{name}"><a href="{url}">{name}</a></td>']
        fields = ("input_usd_per_million", "output_usd_per_million")
        values = [row[field] for field in fields]
        cells.extend(numeric_cell(round_dollars(value)) for value in values)
        variant = row["benchmark_variant"]
        source = f"Artificial Analysis · {variant}" if variant else "Artificial Analysis"
        cached_from = row.get("benchmarks_cached_from")
        if cached_from:
            source += f" · cached benchmark from {cached_from} UTC"
        for field in BENCHMARKS.values():
            cells.append(numeric_cell(row[field], "%" if field.endswith("_pct") else "", source))
        for kind, price in zip(("input", "output"), values):
            rate = escape(str(price)) if price is not None else ""
            cells.append(
                f'<td data-value="" data-price="{rate}"><output for="{kind}-tokens">—</output></td>'
            )
        cells.append('<td data-value="" data-kind="sum"><output>—</output></td>')
        lines.append("<tr>" + "".join(cells) + "</tr>")

    updated = datetime.now().astimezone().strftime("%Y-%m-%d %H:%M %Z")
    return (HTML_PAGE.replace("@@COUNT@@", str(len(rows))).replace("@@UPDATED@@", updated).replace("@@HEADERS@@", "".join(headers))
            .replace("@@ROWS@@", "\n".join(lines)))


def main(argv=None, progress=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=30, help="number of unique paid models (default: 30)")
    parser.add_argument("--format", choices=("html", "json"), default="html")
    parser.add_argument("--output", type=Path, help="HTML path (default: ranking.html beside the script)")
    parser.add_argument("--cache", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.output is not None and args.format != "html":
        parser.error("--output requires --format html")
    if args.limit < 1:
        parser.error("--limit must be at least 1")

    cache = args.cache or (args.output.with_name("benchmarks-cache.json") if args.output else None)
    benchmark_cache = read_benchmark_cache(Path(__file__).with_name("benchmark-seed.json"))
    if cache:
        benchmark_cache.update(read_benchmark_cache(cache))

    params = urlencode({"output_modalities": "text", "order": "most-popular"})
    try:
        if progress:
            progress("Downloading the OpenRouter catalog…")
        models = json.loads(fetch(f"{CATALOG}?{params}"))["data"]["models"]
        if progress:
            progress("Catalog downloaded. Checking prices and benchmarks…")
        rows = select_rows(models, args.limit, progress, benchmark_cache)
        if len(rows) < args.limit:
            raise ValueError(f"only {len(rows)} eligible model groups found")
    except (OSError, EOFError, HTTPException, KeyError, TypeError, ValueError) as error:
        print(f"OpenRouter error: {error}", file=sys.stderr)
        return 1
    if cache:
        for row in rows:
            scores = {name: row[field] for name, field in BENCHMARKS.items() if row[field] is not None}
            if scores and not row["benchmarks_cached_from"]:
                benchmark_cache[row["slug"]] = {"time": time(), "variant": row["benchmark_variant"], "scores": scores}
        try:
            temporary_cache = cache.with_suffix(".tmp")
            temporary_cache.write_text(json.dumps(benchmark_cache), encoding="utf-8")
            temporary_cache.replace(cache)
        except OSError as error:
            print(f"Warning: unable to save benchmark cache: {error}", file=sys.stderr)
    if args.format == "json":
        print(json.dumps(rows, ensure_ascii=False, indent=2))
    else:
        path = args.output or Path(__file__).with_name("ranking.html")
        try:
            temporary = path.with_name(path.name + ".tmp")
            temporary.write_text(html_page(rows), encoding="utf-8")
            temporary.replace(path)
        except OSError as error:
            print(f"Unable to write HTML: {error}", file=sys.stderr)
            return 1
        print(path.resolve())
    return 0


if __name__ == "__main__":
    sys.exit(main())
