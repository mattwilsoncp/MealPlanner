"""Records what a browser test does: one line and one screenshot per step.

The tests need no extra code. ``RecordedChrome`` behaves like ``webdriver.Chrome``
and reports every page load, click and typed text to its ``recorder``. The recorder
only works when SUITE_STEPS_DIR is set, which the testing-suite skill does; a plain
``pytest`` run takes no screenshots.
"""

import base64
import json
import os
import re
from pathlib import Path
from urllib.parse import urlsplit

from selenium import webdriver
from selenium.common.exceptions import WebDriverException
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.remote.webelement import WebElement

# What a person would call the element: its label or its text.
DESCRIBE = """
const el = arguments[0];
const text = node => (node ? node.textContent : '').replace(/\\s+/g, ' ').trim();
const field = el.tagName === 'OPTION' ? el.closest('select') : el;
const label = field.getAttribute('aria-label') || text(field.labels && field.labels[0])
    || field.placeholder || field.title || (field.name || '').replace(/_/g, ' ');
const row = el.closest('tr');
return {
    tag: el.tagName, type: (el.type || '').toLowerCase(), label: label, text: text(el),
    row: row ? text(row.querySelector('td div') || row.cells[1] || row.cells[0]) : '',
};
"""

HIGHLIGHT = """
const el = arguments[0].tagName === 'OPTION' ? arguments[0].closest('select') : arguments[0];
const before = el.getAttribute('style');
el.scrollIntoView({block: 'center'});
el.style.setProperty('outline', '4px solid #d6336c', 'important');
el.style.setProperty('outline-offset', '3px', 'important');
return before;
"""

UNHIGHLIGHT = """
const el = arguments[0].tagName === 'OPTION' ? arguments[0].closest('select') : arguments[0];
if (arguments[1] === null) el.removeAttribute('style'); else el.setAttribute('style', arguments[1]);
"""


class StepRecorder:
    def __init__(self, driver):
        self.driver = driver
        self.root = Path(os.environ["SUITE_STEPS_DIR"]) if "SUITE_STEPS_DIR" in os.environ else None
        self.folder = None

    def start(self, test_name):
        """Begin recording a test, in a folder of its own."""
        if self.root is None:
            return
        slug = re.sub(r"[^a-z0-9]+", "-", test_name.removeprefix("test_").lower()).strip("-")
        self.root.mkdir(parents=True, exist_ok=True)
        number = sum(1 for entry in self.root.iterdir() if entry.is_dir()) + 1
        self.folder = self.root / f"{number:02d}-{slug}"
        self.folder.mkdir()
        self.steps = []

    def note(self, text, element=None, no_image=""):
        """Add a step. ``element`` is outlined in the screenshot.

        ``no_image`` skips the screenshot and says why there is none.
        """
        if self.folder is None:
            return
        step = {"text": text, "path": "", "image": "", "problem": no_image}
        self.steps.append(step)
        if no_image:
            return
        # Recording must never decide a test, so problems here only cost the image.
        try:
            style = self.driver.execute_script(HIGHLIGHT, element) if element else None
            try:
                shot = self.driver.execute_cdp_cmd(
                    "Page.captureScreenshot", {"format": "jpeg", "quality": 70}
                )
                step["path"] = urlsplit(self.driver.current_url).path
            finally:
                if element:
                    self.driver.execute_script(UNHIGHLIGHT, element, style)
            name = f"{len(self.steps):02d}.jpg"
            (self.folder / name).write_bytes(base64.b64decode(shot["data"]))
            step["image"] = name
        except WebDriverException as error:
            step["problem"] = (error.msg or type(error).__name__).splitlines()[0]

    def describe(self, element):
        if self.folder is None:
            return None
        try:
            return self.driver.execute_script(DESCRIBE, element)
        except WebDriverException:
            return {"tag": "", "type": "", "label": "", "text": "element", "row": ""}

    def _last_two_images_match(self):
        images = [step["image"] for step in self.steps[-2:]]
        return (
            len(images) == 2
            and all(images)
            and len({(self.folder / image).read_bytes() for image in images}) == 1
        )

    def finish(self, nodeid, doc, outcome, message):
        """Take the final screenshot, save the steps and return the folder name."""
        if self.folder is None:
            return None
        self.note({"passed": "End of the test", "skipped": "Skipped here"}.get(outcome, "Failed here"))
        if outcome == "passed" and self._last_two_images_match():
            (self.folder / self.steps.pop()["image"]).unlink()
        record = {"test": nodeid, "doc": doc, "outcome": outcome, "message": message, "steps": self.steps}
        (self.folder / "steps.json").write_text(json.dumps(record, indent=1), encoding="utf-8")
        slug, self.folder = self.folder.name, None
        return slug


def _click_text(info):
    if info["tag"] == "OPTION":
        return f"Choose “{info['text']}” in {info['label'] or 'the list'}"
    where = f" for {info['row']}" if info["row"] and info["row"] != info["text"] else ""
    if info["type"] in ("checkbox", "radio"):
        return f"Tick {info['label'] or 'the box'}{where}"
    return f"Click “{info['text'] or info['label'] or info['tag'].lower()}”{where}"


class RecordedElement(WebElement):
    def click(self):
        # Before the click, because the click may replace the page or open a dialog.
        recorder = self.parent.recorder
        if info := recorder.describe(self):
            recorder.note(_click_text(info), self)
        super().click()

    def send_keys(self, *value):
        super().send_keys(*value)
        recorder = self.parent.recorder
        if info := recorder.describe(self):
            typed = "".join(str(part) for part in value)
            names = {code: f"[{name.title()}]" for name, code in vars(Keys).items() if name.isupper()}
            typed = "".join(names.get(character, character) for character in typed)
            shown = "a password" if info["type"] == "password" else f"“{typed}”"
            recorder.note(f"Type {shown} in {info['label'] or 'the field'}", self)


class RecordedChrome(webdriver.Chrome):
    _web_element_cls = RecordedElement

    def __init__(self, *args, **kwargs):
        self.recorder = StepRecorder(self)
        super().__init__(*args, **kwargs)

    def get(self, url):
        super().get(url)
        parts = urlsplit(url)
        self.recorder.note(f"Open {parts.path}{'?' + parts.query if parts.query else ''}")

    def refresh(self):
        super().refresh()
        self.recorder.note("Reload the page")
