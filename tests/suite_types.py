"""The test types of this project, and how a test is assigned to one.

Every collected test gets exactly one type. ``conftest.py`` turns the type into
a pytest marker (``pytest -m contract``) and the testing-suite skill builds one
report per type from the same list, so a type is added or renamed here only.
"""

import re
from typing import NamedTuple


class TestType(NamedTuple):
    __test__ = False  # not a test class, despite the name

    marker: str
    title: str
    description: str


TEST_TYPES = [
    TestType("model", "Model", "Fields, defaults, constraints, cascades and model methods"),
    TestType("form", "Form", "Validation and cleaning of submitted data"),
    TestType("service", "Service", "Business logic and external-service clients, with the network mocked"),
    TestType("view", "View", "Pages and form posts through Django's test client"),
    TestType("contract", "Contract", "Status codes and JSON shape of every API endpoint"),
    TestType("selenium", "Selenium browser", "End-to-end user journeys in a real Chrome"),
]

MARKERS = [t.marker for t in TEST_TYPES]

# First match wins. Matched against the test class name.
_CLASS_RULES = [
    (
        "contract",
        re.compile(
            r"API(?!Key)|Api|^Json|Toggle|MarkIngredientUsed|^Barcode(Lookup|Create)"
            r"|^(RateMeal|MoveMeal|RecipeSelect|ProcessCooking|AddOnHandToMeal)View"
            r"|^ShoppingActionEndpoint"
        ),
    ),
    (
        "view",
        re.compile(
            r"View|Workflow|Flow|ReviewQueue|RecipeEditing|WeekNavigate"
            r"|LinksAndNutrition|ReceiptImport|^AiPlan"
        ),
    ),
    ("form", re.compile(r"Form")),
    ("model", re.compile(r"Model(?!s)|MealType|^AISettings")),
]


def classify(path: str, class_name: str, own_markers: set[str]) -> str:
    """Return the type marker for one test.

    An explicit ``@pytest.mark.<type>`` wins, then the folder, then the class
    name. Anything left over is plain logic, which is a service test.
    """
    explicit = own_markers.intersection(MARKERS)
    if len(explicit) > 1:
        raise ValueError(f"{path}::{class_name} has several types: {sorted(explicit)}")
    if explicit:
        return explicit.pop()
    if "tests/browser/" in path:
        return "selenium"
    if "tests/contract/" in path:
        return "contract"
    for marker, pattern in _CLASS_RULES:
        if pattern.search(class_name):
            return marker
    return "service"
