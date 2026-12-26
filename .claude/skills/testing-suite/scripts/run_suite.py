#!/usr/bin/env python3
"""Run the test suite one type at a time and build a linked HTML report.

    python .claude/skills/testing-suite/scripts/run_suite.py
    python .claude/skills/testing-suite/scripts/run_suite.py --types contract selenium

Writes to test-reports/:

    index.html               summary: breakdown by type, coverage, failures
    types/<type>.html        pytest-html report of one type
    steps/index.html         steps and screenshots of every browser test
    coverage/index.html      line-by-line coverage of all types together

Exits 0 when every test passed, 1 when any test failed or a type did not run.
"""

import argparse
import html
import json
import os
import shutil
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))

from tests.suite_types import TEST_TYPES  # noqa: E402

OUT = ROOT / "test-reports"
WORK = OUT / "data"
STEPS = OUT / "steps"
NO_TESTS_COLLECTED = 5
OUTCOMES = ["passed", "failed", "xfailed", "skipped"]


def python(*args, env=None):
    return subprocess.run(
        [sys.executable, *map(str, args)],
        cwd=ROOT,
        env={**os.environ, **(env or {})},
        capture_output=True,
        text=True,
    )


def run_type(test_type):
    """Run one type under coverage and return its results."""
    marker = test_type.marker
    junit = WORK / f"{marker}.xml"
    data_file = WORK / f".coverage.{marker}"
    started = time.monotonic()
    process = python(
        "-m", "coverage", "run", f"--data-file={data_file}",
        "-m", "pytest", "-m", marker,
        f"--junitxml={junit}",
        f"--html={OUT / 'types' / f'{marker}.html'}", "--self-contained-html",
        env={"SUITE_REPORT_TITLE": f"{test_type.title} tests", "SUITE_STEPS_DIR": str(STEPS)},
    )  # fmt: skip
    (WORK / f"{marker}.log").write_text(process.stdout + process.stderr)
    result = {
        "type": test_type,
        "seconds": time.monotonic() - started,
        "tests": read_junit(junit) if junit.exists() else [],
        "data_file": data_file,
        "problem": "",
    }
    if process.returncode not in (0, 1, NO_TESTS_COLLECTED):
        tail = (process.stdout + process.stderr).strip().splitlines()[-15:]
        result["problem"] = "\n".join(tail) or f"pytest exited with {process.returncode}"
    return result


def read_junit(path):
    tests = []
    for case in ET.parse(path).getroot().iter("testcase"):
        outcome, message = "passed", ""
        for child in case:
            if child.tag in ("failure", "error"):
                outcome, message = "failed", child.get("message", "")
                break
            if child.tag == "skipped":
                expected = child.get("type") == "pytest.xfail"
                outcome = "xfailed" if expected else "skipped"
                message = child.get("message") or ""
        classname = case.get("classname", "")
        tests.append(
            {
                "name": case.get("name"),
                "where": classname,
                "app": classname.split(".")[0] or "(collection)",
                "outcome": outcome,
                "message": message,
            }
        )
    return tests


def coverage_percent(data_file):
    """Line coverage of one data file, per app and overall."""
    target = WORK / "coverage.json"
    process = python("-m", "coverage", "json", f"--data-file={data_file}", "-o", target, "-q")
    if process.returncode:
        raise SystemExit(f"coverage json failed:\n{process.stdout}{process.stderr}")
    report = json.loads(target.read_text())
    apps = defaultdict(lambda: [0, 0])
    for name, entry in report["files"].items():
        app = apps[Path(name).parts[0]]
        app[0] += entry["summary"]["covered_lines"]
        app[1] += entry["summary"]["num_statements"]
    return report["totals"], {name: tuple(counts) for name, counts in sorted(apps.items())}


def combine_coverage(results):
    files = [r["data_file"] for r in results if r["data_file"].exists()]
    if not files:
        return None, {}
    for result in results:
        if result["data_file"].exists():
            result["coverage"] = coverage_percent(result["data_file"])[0]
    combined = WORK / ".coverage"
    process = python("-m", "coverage", "combine", "--keep", f"--data-file={combined}", *files)
    if process.returncode:
        raise SystemExit(f"coverage combine failed:\n{process.stdout}{process.stderr}")
    python(
        "-m", "coverage", "html", f"--data-file={combined}", "-d", OUT / "coverage", "-q",
        "--title=MealPlanner coverage",
    )  # fmt: skip
    return coverage_percent(combined)


# HTML. Monochrome tokens from DESIGN.md; a state is always an icon plus a word.

STYLE = """
:root { --page:#f8f9fa; --card:#fff; --raised:#e9ecef; --line:#dee2e6; --strong:#adb5bd;
        --ink:#212529; --ink2:#495057; --muted:#6c757d;
        --mono:'JetBrains Mono',Menlo,Consolas,monospace; }
* { box-sizing:border-box }
body { margin:0; background:var(--page); color:var(--ink); font:400 16px/1.45 'DM Sans','Helvetica Neue',Arial,sans-serif }
main { max-width:1120px; margin:0 auto; padding:56px 32px 80px }
h1,h2 { font-family:'Space Grotesk','DM Sans','Helvetica Neue',Arial,sans-serif; font-weight:500; margin:0 }
h1 { font-size:clamp(32px,5vw,56px); line-height:1.03 }
h2 { font-size:24px; margin:56px 0 4px }
a { color:var(--ink); text-underline-offset:3px } a:hover { background:var(--raised) }
.sub { color:var(--ink2); margin:12px 0 0 } .note { color:var(--muted); font-size:14px; margin:0 0 16px }
.tiles { display:grid; grid-template-columns:repeat(auto-fit,minmax(150px,1fr)); gap:12px; margin-top:32px }
.tile,.panel { background:var(--card); border:1px solid var(--line); border-radius:6px }
.tile { padding:16px 20px } .tile b { display:block; font:500 32px/1.1 'Space Grotesk','DM Sans',Arial,sans-serif }
.tile span, th { font:500 11px/1.4 var(--mono); letter-spacing:.08em; text-transform:uppercase; color:var(--muted) }
.panel { overflow-x:auto }
table { border-collapse:collapse; width:100% }
th,td { text-align:left; padding:12px 14px; border-bottom:1px solid var(--line); vertical-align:top }
th { white-space:nowrap } tbody tr:last-child td, tfoot td { border-bottom:0 } tbody tr:hover { background:var(--page) }
tfoot td { border-top:1px solid var(--strong); font-weight:600 }
.n { text-align:right; font-variant-numeric:tabular-nums; white-space:nowrap } .zero { color:var(--strong) }
.d { color:var(--muted); font-size:14px } .state { white-space:nowrap }
.bad { font-weight:700 } .meter { width:88px; margin-top:8px; height:8px; border-radius:4px; background:var(--raised); overflow:hidden }
.meter i { display:block; height:100%; background:var(--ink) }
code,pre { font:13px/1.5 var(--mono); overflow-wrap:anywhere } pre { white-space:pre-wrap; margin:0 }
.btn { display:inline-block; margin:16px 8px 0 0; padding:10px 18px; border:1px solid var(--ink); border-radius:4px; background:var(--ink); color:#fff; text-decoration:none }
.btn:hover { background:var(--card); color:var(--ink) }
.toc { columns:2 340px; margin:24px 0 0; padding:0; list-style:none } .toc li { margin-bottom:8px; break-inside:avoid }
.steps { display:grid; grid-template-columns:repeat(auto-fill,minmax(300px,1fr)); gap:24px 16px; margin:16px 0 0; padding:0; list-style:none }
.steps li { min-width:0 } .steps p { margin:0 0 8px; overflow-wrap:anywhere } .steps b { font:500 13px var(--mono); margin-right:6px }
.steps img, .blank { display:block; width:100%; border:1px solid var(--line); border-radius:4px; background:var(--card) }
.steps a:hover img { border-color:var(--ink) } .blank { display:grid; aspect-ratio:8/5; place-items:center; padding:16px; text-align:center; color:var(--muted); font-size:14px }
"""

esc = html.escape


def number(value, strong=False):
    kind = "n zero" if not value else "n bad" if strong else "n"
    return f'<td class="{kind}">{value:,}</td>'


def table(head, rows, foot=""):
    # A leading "#" marks a numeric column.
    cells = "".join(
        f'<th class="n">{esc(h[1:])}</th>' if h.startswith("#") else f"<th>{esc(h)}</th>" for h in head
    )
    foot = f"<tfoot><tr>{foot}</tr></tfoot>" if foot else ""
    return (
        f'<div class="panel"><table><thead><tr>{cells}</tr></thead>'
        f"<tbody>{''.join(rows)}</tbody>{foot}</table></div>"
    )


def state(result):
    if result["problem"]:
        return '<span class="state bad">✕ Did not run</span>'
    counts = result["counts"]
    if counts["failed"]:
        return '<span class="state bad">✕ Failing</span>'
    if not result["tests"]:
        return '<span class="state">– No tests</span>'
    if counts["skipped"] == len(result["tests"]):
        return '<span class="state bad">– All skipped</span>'
    return '<span class="state">✓ Passing</span>'


def meter(percent):
    return f'<div class="meter" aria-hidden="true"><i style="width:{percent:.1f}%"></i></div>'


def report_link(result, label):
    marker = result["type"].marker
    if (OUT / "types" / f"{marker}.html").exists():
        return f'<a href="types/{marker}.html">{esc(label)}</a>'
    return esc(label)


def type_section(results, totals, tests):
    rows = []
    for result in results:
        test_type, counts = result["type"], result["counts"]
        coverage = result.get("coverage")
        rows.append(
            f"<tr><td>{report_link(result, test_type.title)}"
            f'<div class="d">{esc(test_type.description)}</div></td>'
            f"<td>{state(result)}</td>{number(len(result['tests']))}{number(counts['passed'])}"
            f"{number(counts['failed'], strong=True)}{number(counts['xfailed'])}{number(counts['skipped'])}"
            f'<td class="n">{result["seconds"]:.1f}s</td>'
            f'<td class="n">{coverage["percent_covered"]:.1f}%</td></tr>'
            if coverage
            else f"<tr><td>{report_link(result, test_type.title)}</td><td>{state(result)}</td>"
            f'<td colspan="7" class="d">See test-reports/data/{test_type.marker}.log</td></tr>'
        )
    foot = "<td>All types</td><td></td>" + number(len(tests)) + "".join(
        number(totals[o], strong=o == "failed") for o in OUTCOMES
    )
    head = ["Type", "Result", "#Tests", "#Passed", "#Failed", "#Known bugs", "#Skipped", "#Time", "#Coverage alone"]
    return (
        "<h2>Breakdown by type</h2>"
        '<p class="note">Every test has exactly one type. Open a type for its pytest-html report.</p>'
        + table(head, rows, foot + "<td></td><td></td>")
    )


def app_section(results, apps):
    by_app = defaultdict(Counter)
    for result in results:
        for test in result["tests"]:
            by_app[test["app"]][result["type"].marker] += 1
    rows = []
    for app in sorted(set(apps) | set(by_app)):
        name = "tests/ (cross-app)" if app == "tests" else app
        cells = "".join(number(by_app[app][r["type"].marker]) for r in results)
        covered, lines = apps.get(app, (0, 0))
        if lines:
            percent = 100 * covered / lines
            coverage = f'<td class="n">{percent:.1f}%</td><td>{meter(percent)}</td><td class="n">{covered:,} / {lines:,}</td>'
        else:
            coverage = '<td class="n zero">–</td><td></td><td class="n zero">–</td>'
        rows.append(f"<tr><td>{esc(name)}</td>{cells}{number(sum(by_app[app].values()))}{coverage}</tr>")
    head = ["App", *(f"#{r['type'].marker}" for r in results), "#Tests", "#Coverage", "", "#Lines"]
    return (
        "<h2>Tests and coverage by app</h2>"
        '<p class="note">Coverage counts lines of application code run by any type of test.</p>'
        + table(head, rows)
    )


def list_section(title, note, results, outcome):
    rows = []
    for result in results:
        for test in result["tests"]:
            if test["outcome"] == outcome:
                message = test["message"].strip()
                message = message[:400] + "…" if len(message) > 400 else message
                rows.append(
                    f"<tr><td>{report_link(result, result['type'].title)}</td>"
                    f'<td><code>{esc(test["name"])}</code><div class="d">{esc(test["where"])}</div></td>'
                    f"<td><pre>{esc(message)}</pre></td></tr>"
                )
    if not rows:
        return ""
    return f'<h2>{title}</h2><p class="note">{note}</p>' + table(["Type", "Test", "Reason"], rows)


def read_steps():
    """The recorded browser tests, in the order they ran."""
    return [
        {**json.loads(path.read_text(encoding="utf-8")), "slug": path.parent.name}
        for path in sorted(STEPS.glob("*/steps.json"))
    ]


def build_steps_page(recorded, started):
    """One section per browser test: its steps in order, each with its screenshot."""
    icons = {"passed": "✓ Passed", "failed": "✕ Failed", "known bug": "✕ Known bug", "skipped": "– Skipped"}
    links, sections = [], []
    for test in recorded:
        name = test["test"].split("::")[-1]
        base, _, parameter = name.removeprefix("test_").partition("[")
        title = base.replace("_", " ").capitalize() + (f": {parameter.rstrip(']')}" if parameter else "")
        kind = "state" if test["outcome"] == "passed" else "state bad"
        result = f'<span class="{kind}">{icons[test["outcome"]]}</span>'
        links.append(f'<li>{result} <a href="#{test["slug"]}">{esc(title)}</a></li>')
        steps = []
        for number, step in enumerate(test["steps"], 1):
            if step["image"]:
                source = esc(f"{test['slug']}/{step['image']}")
                picture = (
                    f'<a href="{source}"><img src="{source}" loading="lazy" '
                    f'alt="Screenshot of step {number}: {esc(step["text"])}"></a>'
                )
            else:
                picture = f'<div class="blank">{esc(step["problem"] or "No screenshot.")}</div>'
            path = f'<div class="d">{esc(step["path"])}</div>' if step["path"] else ""
            steps.append(f'<li><p><b>{number}</b>{esc(step["text"])}{path}</p>{picture}</li>')
        doc = f'<p class="note">{esc(" ".join(test["doc"].split()))}</p>' if test["doc"] else ""
        message = f'<pre>{esc(test["message"].strip()[:600])}</pre>' if test["message"] else ""
        sections.append(
            f'<section id="{test["slug"]}"><h2>{esc(title)}</h2>'
            f'<p class="note">{result} · <code>{esc(test["test"])}</code></p>{doc}{message}'
            f'<ol class="steps">{"".join(steps)}</ol></section>'
        )
    page = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Browser test steps</title><style>{STYLE}</style></head><body><main>
<p><a href="../index.html">&larr; Back to the suite summary</a></p>
<h1>What each browser test did.</h1>
<p class="sub">{started:%B} {started.day}, {started:%Y at %H:%M}. The outlined element is the one the test is about to click, or has just filled in. Select a screenshot to enlarge it.</p>
<ul class="toc">{''.join(links)}</ul>
{''.join(sections)}
</main></body></html>
"""
    (STEPS / "index.html").write_text(page, encoding="utf-8")


def build_index(results, coverage, apps, started):
    tests = [test for result in results for test in result["tests"]]
    totals = Counter(test["outcome"] for test in tests)
    broken = [r for r in results if r["problem"]]
    if broken:
        headline = f"{len(broken)} test type{'s' * (len(broken) > 1)} did not run."
    elif totals["failed"]:
        headline = f"{totals['failed']} of {len(tests):,} tests failed."
    elif not tests:
        headline = "No tests ran."
    else:
        headline = "No tests failed."
    percent = f"{coverage['percent_covered']:.1f}%" if coverage else "–"
    tiles = [
        ("Tests", f"{len(tests):,}"),
        ("✓ Passed", f"{totals['passed']:,}"),
        ("✕ Failed", f"{totals['failed']:,}"),
        ("Known bugs", f"{totals['xfailed']:,}"),
        ("Skipped", f"{totals['skipped']:,}"),
        ("Line coverage", percent),
    ]
    left_out = [t.title for t in TEST_TYPES if t not in [r["type"] for r in results]]
    partial = f" Partial run, without: {', '.join(left_out)}." if left_out else ""
    problems = "".join(
        f'<h2>{esc(r["type"].title)} tests did not run</h2><div class="panel" style="padding:16px"><pre>{esc(r["problem"])}</pre></div>'
        for r in broken
    )
    links = '<a class="btn" href="coverage/index.html">Open line-by-line coverage</a>' if coverage else ""
    if (STEPS / "index.html").exists():
        links += '<a class="btn" href="steps/index.html">Open browser steps and screenshots</a>'
    page = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>MealPlanner test report</title><style>{STYLE}</style></head><body><main>
<h1>{headline}</h1>
<p class="sub">MealPlanner test report, {started:%B} {started.day}, {started:%Y at %H:%M}.{esc(partial)}</p>
<div class="tiles">{''.join(f'<div class="tile"><span>{label}</span><b>{value}</b></div>' for label, value in tiles)}</div>
{links}
{problems}
{type_section(results, totals, tests)}
{list_section("Failed tests", "The first lines of each failure. The full traceback is in the report of its type.", results, "failed")}
{app_section(results, apps)}
{list_section("Known bugs", "Tests marked xfail: they describe correct behaviour that the app does not have yet. Once a bug is fixed its test fails until the mark is removed.", results, "xfailed")}
{list_section("Skipped tests", "These did not check anything in this run.", results, "skipped")}
</main></body></html>
"""
    (OUT / "index.html").write_text(page, encoding="utf-8")
    return totals


def print_summary(results, totals, coverage):
    row = "{:<18}{:>7}{:>8}{:>8}{:>12}{:>9}{:>8}{:>10}"
    print(row.format("Type", "Tests", "Passed", "Failed", "Known bugs", "Skipped", "Time", "Coverage"))
    for r in results:
        c = r["counts"]
        alone = f"{r['coverage']['percent_covered']:.1f}%" if "coverage" in r else "-"
        print(row.format(r["type"].title, len(r["tests"]), c["passed"], c["failed"], c["xfailed"],
                         c["skipped"], f"{r['seconds']:.1f}s", alone))  # fmt: skip
    overall = f"{coverage['percent_covered']:.1f}%" if coverage else "-"
    print(row.format("Total", sum(totals.values()), totals["passed"], totals["failed"],
                     totals["xfailed"], totals["skipped"], "", overall))  # fmt: skip
    for r in results:
        if r["problem"]:
            print(f"\n{r['type'].title} tests did not run:\n{r['problem']}")
        for test in r["tests"]:
            if test["outcome"] == "failed":
                print(f"FAILED [{r['type'].marker}] {test['where']}::{test['name']}")
    print(f"\nReport: {OUT / 'index.html'}")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--types", nargs="+", choices=[t.marker for t in TEST_TYPES], help="run only these types"
    )
    parser.add_argument("--jobs", type=int, default=3, help="types to run at once (default 3)")
    args = parser.parse_args()

    selected = [t for t in TEST_TYPES if not args.types or t.marker in args.types]
    # One PostgreSQL test database cannot be shared by runs at the same time.
    jobs = 1 if os.environ.get("TEST_DATABASE_URL") else max(1, args.jobs)

    # Start clean, so a report left from an earlier run is never taken for a new one.
    for folder in (OUT / "types", OUT / "coverage", STEPS, WORK):
        shutil.rmtree(folder, ignore_errors=True)
    (OUT / "index.html").unlink(missing_ok=True)
    (OUT / "types").mkdir(parents=True)
    WORK.mkdir()

    started = datetime.now()
    with ThreadPoolExecutor(jobs) as pool:
        results = list(pool.map(run_type, selected))
    for result in results:
        result["counts"] = Counter(test["outcome"] for test in result["tests"])
    coverage, apps = combine_coverage(results)
    if recorded := read_steps():
        build_steps_page(recorded, started)
    totals = build_index(results, coverage, apps, started)
    print_summary(results, totals, coverage)
    return 1 if totals["failed"] or not totals or any(r["problem"] for r in results) else 0


if __name__ == "__main__":
    sys.exit(main())
