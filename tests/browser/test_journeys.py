"""End-to-end journeys in a real browser.

Each test does what a person does (types, clicks, confirms) and then checks both
what the page shows and what was saved.
"""

from datetime import date, timedelta
from urllib.parse import urlsplit

import pytest
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import Select

from accounts.models import CustomUser
from inventory.models import InventoryItem
from meal_planner_app.models import MealPlan
from ratings.models import Rating
from recipes.models import Recipe
from shopping.models import ShoppingListItem, ShoppingListWeek


def css(browser, selector):
    return browser.find_element(By.CSS_SELECTOR, selector)


def fill(browser, name, value):
    field = css(browser, f"[name='{name}']")
    field.clear()
    field.send_keys(value)


def click_button(browser, text):
    # Compared in the source, because CSS shows many labels in capitals.
    button = browser.find_element(
        By.XPATH, f"//main//button[contains(normalize-space(.), '{text}')]"
        f" | //section//button[contains(normalize-space(.), '{text}')]"
    )
    browser.execute_script("arguments[0].scrollIntoView({block: 'center'})", button)
    button.click()


def set_date(browser, name, value):
    # Typing into a date input depends on the browser's language.
    browser.execute_script(
        "arguments[0].value = arguments[1]", css(browser, f"[name='{name}']"), value.isoformat()
    )
    browser.recorder.note(f"Set the date to {value.isoformat()}", css(browser, f"[name='{name}']"))


def answer_confirm(browser, accept):
    alert = browser.wait.until(EC.alert_is_present())
    browser.recorder.note(
        f"Answer “{alert.text}” with {'OK' if accept else 'Cancel'}",
        no_image="Browser dialogs do not appear in screenshots.",
    )
    alert.accept() if accept else alert.dismiss()


def body_text(browser):
    return css(browser, "body").text


def wait_for_path(browser, path):
    browser.wait.until(lambda b: urlsplit(b.current_url).path == path)


@pytest.fixture
def recipe(user):
    return Recipe.objects.create(
        household=user.household, title="Lentil Curry", description="Weeknight", needs_review=False
    )


@pytest.fixture
def shopping_list(user):
    monday = date.today() - timedelta(days=date.today().weekday())
    week = ShoppingListWeek.objects.create(household=user.household, week_start=monday)
    return [
        ShoppingListItem.objects.create(shopping_week=week, name=name, category="produce")
        for name in ("Basil", "Garlic")
    ]


# Accounts


def test_register_creates_a_household_and_signs_in(browser):
    browser.open("/accounts/register/")
    fill(browser, "email", "new@example.com")
    fill(browser, "username", "newcook")
    fill(browser, "password1", "browser-pass-123")
    fill(browser, "password2", "browser-pass-123")
    Select(css(browser, "#id_household_name")).select_by_value("__other__")
    css(browser, "#id_household_name_text").send_keys("The New Kitchen")
    click_button(browser, "Create Account")

    wait_for_path(browser, "/")
    assert browser.get_cookie("sessionid")
    assert CustomUser.objects.get(username="newcook").household.name == "The New Kitchen"


def test_login_with_wrong_then_right_password(browser, user):
    browser.open("/accounts/login/?next=/inventory/")
    fill(browser, "username", user.email)
    fill(browser, "password", "wrong")
    click_button(browser, "Sign In")
    browser.wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, ".alert")))
    assert browser.get_cookie("sessionid") is None

    fill(browser, "username", user.email)
    fill(browser, "password", "browser-pass-123")
    click_button(browser, "Sign In")
    wait_for_path(browser, "/inventory/")


def test_signed_out_visitor_is_sent_to_login(browser):
    browser.open("/planner/")
    wait_for_path(browser, "/accounts/login/")


def test_sign_out_from_the_user_menu(signed_in):
    signed_in.open("/")
    if not signed_in.execute_script("return Boolean(window.Alpine)"):
        pytest.skip("Alpine.js did not load from cdn.jsdelivr.net, so menus cannot open")
    sign_out = css(signed_in, "nav form[action='/accounts/logout/'] button")
    assert not sign_out.is_displayed()
    css(signed_in, "nav .avatar").click()
    signed_in.wait.until(lambda b: sign_out.is_displayed())
    sign_out.click()
    wait_for_path(signed_in, "/accounts/login/")


# Inventory


def test_add_an_inventory_item(signed_in, user):
    signed_in.open("/inventory/add/")
    fill(signed_in, "name", "Olive Oil")
    fill(signed_in, "quantity", "2")
    Select(css(signed_in, "[name='unit']")).select_by_value("bottle")
    Select(css(signed_in, "[name='category']")).select_by_value("pantry")
    click_button(signed_in, "Add Item")

    wait_for_path(signed_in, "/inventory/")
    assert "Olive Oil" in body_text(signed_in)
    item = InventoryItem.objects.get(household=user.household)
    assert (item.name, item.quantity, item.unit, item.category) == ("Olive Oil", 2, "bottle", "pantry")


def test_delete_an_inventory_item_asks_first(signed_in, user):
    InventoryItem.objects.create(household=user.household, name="Old Milk", category="dairy")
    signed_in.open("/inventory/")

    css(signed_in, ".js-inventory-delete-btn").click()
    answer_confirm(signed_in, accept=False)
    assert InventoryItem.objects.count() == 1

    row = css(signed_in, "#js-inventory-list tbody tr")
    css(signed_in, ".js-inventory-delete-btn").click()
    answer_confirm(signed_in, accept=True)
    signed_in.wait.until(EC.staleness_of(row))
    signed_in.wait.until(EC.visibility_of_element_located((By.ID, "js-inventory-empty")))
    assert not InventoryItem.objects.exists()


def test_assign_a_category_from_the_list(signed_in, user):
    item = InventoryItem.objects.create(household=user.household, name="Apples", category="other")
    signed_in.open("/inventory/")
    select = css(signed_in, ".js-inventory-assign-category")
    Select(select).select_by_value("produce")
    signed_in.wait.until(EC.staleness_of(select))
    item.refresh_from_db()
    assert item.category == "produce"


# Shopping


def test_check_off_a_shopping_item(signed_in, shopping_list):
    basil, _ = shopping_list
    signed_in.open("/shopping/")
    row = css(signed_in, f"#item-row-{basil.pk}")
    row.find_element(By.CSS_SELECTOR, "input[type=checkbox]").click()
    signed_in.wait.until(lambda b: "0.5" in row.get_attribute("style"))

    signed_in.refresh()
    assert css(signed_in, f"#item-row-{basil.pk} input").is_selected()


def test_delete_one_shopping_item(signed_in, shopping_list):
    basil, garlic = shopping_list
    signed_in.open("/shopping/")
    row = css(signed_in, f"#item-row-{basil.pk}")
    row.find_element(By.TAG_NAME, "button").click()
    answer_confirm(signed_in, accept=True)
    signed_in.wait.until(EC.staleness_of(row))
    assert list(ShoppingListItem.objects.all()) == [garlic]


def test_clear_the_shopping_week(signed_in, shopping_list):
    signed_in.open("/shopping/")
    click_button(signed_in, "Clear All")
    answer_confirm(signed_in, accept=True)
    signed_in.wait.until(
        EC.text_to_be_present_in_element((By.TAG_NAME, "body"), "No shopping items.")
    )
    assert not ShoppingListItem.objects.exists()


# Recipes


def test_create_a_recipe_with_ingredients_and_steps(signed_in, user):
    signed_in.open("/recipes/new/")
    fill(signed_in, "title", "Garlic Bread")
    fill(signed_in, "description", "Crisp and quick")
    if not signed_in.find_elements(By.NAME, "ingredient_name"):
        click_button(signed_in, "Add Ingredient")
    click_button(signed_in, "Add Ingredient")
    for field, name in zip(
        signed_in.find_elements(By.NAME, "ingredient_name"), ("Baguette", "Garlic"), strict=False
    ):
        field.send_keys(name)
    click_button(signed_in, "Add Step")
    signed_in.find_elements(By.NAME, "instruction_text")[0].send_keys("Bake until golden.")
    click_button(signed_in, "Create Recipe")

    signed_in.wait.until(lambda b: "/recipes/new/" not in b.current_url)
    recipe = Recipe.objects.get(household=user.household)
    assert {link.ingredient.name for link in recipe.ingredients.all()} == {"Baguette", "Garlic"}
    assert [step.text for step in recipe.instruction_set.all()] == ["Bake until golden."]
    signed_in.open(f"/recipes/{recipe.pk}/")
    assert "Garlic Bread" in body_text(signed_in)
    assert "Bake until golden." in body_text(signed_in)


def test_rate_a_recipe(signed_in, user, recipe):
    signed_in.open(f"/recipes/{recipe.pk}/")
    signed_in.find_element(By.CSS_SELECTOR, "[onclick*='rating_modal'][onclick*='showModal']").click()
    dialog = css(signed_in, "#rating_modal")
    signed_in.wait.until(lambda b: dialog.is_displayed())
    Select(dialog.find_element(By.NAME, "score")).select_by_value("4")
    dialog.find_element(By.CSS_SELECTOR, "button[type=submit]").click()
    signed_in.wait.until(EC.staleness_of(dialog))
    assert Rating.objects.get(recipe=recipe, user=user).score == 4


def test_mark_a_recipe_as_on_hand(signed_in, recipe):
    signed_in.open(f"/recipes/{recipe.pk}/")
    button = css(signed_in, "[onclick^='toggleOnHandIdea']")
    button.click()
    signed_in.wait.until(EC.staleness_of(button))
    recipe.refresh_from_db()
    assert recipe.on_hand_idea


def test_delete_a_recipe(signed_in, recipe):
    signed_in.open(f"/recipes/{recipe.pk}/delete/")
    click_button(signed_in, "Delete Recipe")
    wait_for_path(signed_in, "/recipes/")
    assert not Recipe.objects.exists()


# Planner


def test_plan_a_meal_with_a_side_dish(signed_in, recipe):
    today = date.today()
    signed_in.open("/meal/add/")
    set_date(signed_in, "meal_date", today)
    Select(css(signed_in, "[name='meal_type']")).select_by_value("dinner")
    Select(css(signed_in, "[name='recipe']")).select_by_visible_text(recipe.title)
    css(signed_in, "#add-side-dish").click()
    signed_in.wait.until(
        EC.element_to_be_clickable((By.CSS_SELECTOR, "[name$='-custom_side']"))
    ).send_keys("Rice")
    click_button(signed_in, "Save Meal")

    wait_for_path(signed_in, "/planner/")
    assert recipe.title in body_text(signed_in)
    meal = MealPlan.objects.get()
    assert (meal.meal_date, meal.meal_type, meal.recipe) == (today, "dinner", recipe)
    assert [side.custom_side for side in meal.side_dishes.all()] == ["Rice"]


# Every main page


@pytest.mark.parametrize(
    "path",
    [
        "/",
        "/inventory/",
        "/inventory/barcode/",
        "/inventory/stores/",
        "/inventory/settings/categories/",
        "/planner/",
        "/preferences/",
        "/on-hand/",
        "/cooking/",
        "/shopping/",
        "/shopping/discovery/",
        "/recipes/",
        "/recipes/import/",
        "/reviews/queue/",
        "/tools/backup/",
        "/tools/upc-usage/",
    ],
)
def test_page_opens_without_script_errors(signed_in, live_server, path):
    signed_in.open(path)
    assert css(signed_in, "h1").is_displayed()
    # Only this app's own problems: CDN files may be unreachable on the test machine.
    errors = [
        entry["message"]
        for entry in signed_in.get_log("browser")
        if entry["level"] == "SEVERE"
        and live_server.url in entry["message"]
        and "tailwind is not defined" not in entry["message"]
    ]
    assert errors == []
