---
name: testing-suite
description: "Create, run and report on MealPlanner tests by type (model, form, service, view, contract, Selenium browser) with pytest-html, coverage and one linked HTML summary. Use when asked to write or generate tests, run the test suite, add browser/end-to-end or API contract tests, check coverage, or build a test report."
---

# Testing suite

Writes tests, runs them one type at a time, and builds `test-reports/index.html`: a
breakdown by type that links to a pytest-html report per type, to the coverage report, and
to a page with the steps and screenshots of every browser test.

To fill the gaps of a single app listed in `TEST_GUIDE.md`, `test-gap-filler` has
patterns for model, form and view tests. Come back here to run and report.

## 1. Set up (once)

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
```

Chrome must be installed. Selenium finds or downloads the matching driver itself.

## 2. Run and report

```bash
.venv/bin/python .claude/skills/testing-suite/scripts/run_suite.py
```

It takes about a minute and exits 1 if anything failed. Options:

- `--types contract selenium` runs only those types. The summary says it is partial.
- `--jobs 1` runs types one after another on a small machine.
- `HEADED=1` shows the browser window.
- `SELENIUM_CHROME_BINARY` and `SELENIUM_CHROME_ARGS` choose another Chrome or add switches.
- `TEST_DATABASE_URL` runs on PostgreSQL instead of in-memory SQLite.

| Output in `test-reports/` (not committed) | Contents |
|---|---|
| `index.html` | Totals, breakdown by type and by app, failures, known bugs, skips |
| `types/<type>.html` | pytest-html report. Failed browser tests include a screenshot |
| `steps/index.html` | Every browser test: the steps it took, each with a screenshot |
| `coverage/index.html` | Line-by-line coverage of all types together |
| `data/<type>.log` | Raw pytest output, for when a type did not run |

While fixing something, run just that test: `.venv/bin/python -m pytest path::test -x`.

## 3. Write tests

Pick the cheapest type that would catch the bug.

| Type | Write it when | Where |
|---|---|---|
| `model` | A field, constraint, cascade or model method matters | `<app>/tests/`, class `...ModelTests` |
| `form` | Input is validated or cleaned | `<app>/tests/`, class `...FormTests` |
| `service` | There is logic outside a view, or an external client (mock the network) | `<app>/tests/` |
| `view` | A page renders, redirects or saves a form | `<app>/tests/`, class `...ViewTests` |
| `contract` | JavaScript or another client reads JSON from a URL | `tests/contract/test_api_contracts.py` |
| `selenium` | The behaviour needs JavaScript, a dialog or several pages | `tests/browser/` |

`tests/suite_types.py` assigns each test exactly one type: an explicit
`@pytest.mark.<type>`, then the folder, then the class name; the rest is `service`. If a
test lands in the wrong type, add the marker. Add or rename types in that file only.

**Contract tests.** Add one `Endpoint(...)` with the URL name, method, sample data and
exact JSON shape. The status, login, other-household and wrong-method tests follow from
it. `test_every_api_route_has_a_contract` fails until each `api/` route has an entry.

**Browser tests.** Use the `signed_in` fixture (or `browser` when signed out), then
`signed_in.open("/path/")`. Act as a person would, wait with `browser.wait.until(...)`
and never `time.sleep`, then check both the page and the database. Give new pages a line
in `test_page_opens_without_script_errors`.

**Steps and screenshots.** Page loads, clicks, choices and typed text are recorded by
`tests/browser/steps.py` without extra code, and passwords are never written out. So that
the steps read well:

- Drive the page with `.click()`, `.send_keys()`, `Select` and `browser.open()`.
- An action done with `execute_script` is not seen. Add
  `browser.recorder.note("Drag the meal to Friday", element)` after it.
- Answer dialogs with the `answer_confirm` helper, which records the question and answer.
- Reach a page the way a person would (menu, button, form) when that route is part of what
  the test covers; open its address directly when it is not.
- Name the test after what it shows. The name is its title on the page.

Before editing application code, follow the GitNexus rules in `CLAUDE.md`.

## 4. When a test fails

Decide which side is wrong before changing anything:

- **The app is wrong:** report it. If it is not being fixed now, mark the test
  `@pytest.mark.xfail(strict=True, reason="what is broken")`. It is then listed under
  "Known bugs", and fails as soon as the bug is fixed, so the mark gets removed.
- **The test is out of date:** update it, and say which behaviour changed.

Never delete, skip or loosen a test to get a passing run.

## 5. Tell the user

Give the breakdown by type that the script prints, the coverage, what failed and why,
any known bugs or skips, and the path to `test-reports/index.html`. If browser tests ran, also point to
`test-reports/steps/index.html`. Say when the run was
partial. If new tests were written, count those by type separately from existing ones.

## Pitfalls

- pytest only collects `test_*.py`, `tests.py` and `tests_*.py` (`pytest.ini`). Do not put
  a `tests.py` beside a `tests/` package: Python imports only the package.
- Pages load Tailwind and Alpine.js from CDNs. Without internet access, tests that need
  Alpine skip and say so.
- `transactional_db` and `live_server` empty the database after each test, including rows
  added by migrations. Create the data a test needs.
