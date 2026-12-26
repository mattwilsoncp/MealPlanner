"""One household with one of everything, so every endpoint has data to return."""

from datetime import date, timedelta
from types import SimpleNamespace

import pytest

from accounts.models import CustomUser
from household.models import Household
from ingredients.models import Ingredient, IngredientLink
from instructions.models import Instruction
from inventory.models import InventoryItem
from meal_planner_app.models import MealPlan, SideDish
from recipes.models import Recipe
from shopping.models import ShoppingListItem, ShoppingListWeek
from tags.models import RecipeTag, Tag


@pytest.fixture
def world(db):
    """Objects owned by ``world.user``, plus ``world.outsider`` in another household."""
    home = Household.objects.create(name="Contract Home")
    user = CustomUser.objects.create_user(
        username="contract", email="contract@example.com", password="pw", household=home
    )
    outsider = CustomUser.objects.create_user(
        username="outsider",
        email="outsider@example.com",
        password="pw",
        household=Household.objects.create(name="Other Home"),
    )
    recipe = Recipe.objects.create(
        household=home,
        title="Tomato Soup",
        description="Simple soup",
        needs_review=False,
        on_hand_idea=True,
        leftover_worthy=True,
    )
    tag = Tag.objects.create(household=home, name="Soup")
    RecipeTag.objects.create(recipe=recipe, tag=tag)
    item = InventoryItem.objects.create(
        household=home,
        name="Tomato",
        quantity=4,
        barcode="012345678905",
        expiration_date=date.today() + timedelta(days=2),
    )
    ingredient = Ingredient.objects.create(household=home, name="Tomato")
    link = IngredientLink.objects.create(
        recipe=recipe, ingredient=ingredient, quantity=2, unit="piece", inventory_item=item
    )
    Instruction.objects.create(recipe=recipe, step_number=1, text="Simmer.")
    meal = MealPlan.objects.create(
        household=home, meal_date=date.today(), meal_type="dinner", recipe=recipe
    )
    SideDish.objects.create(meal_plan=meal, custom_side="Bread")
    week = ShoppingListWeek.objects.create(
        household=home, week_start=date.today() - timedelta(days=date.today().weekday())
    )
    shopping_item = ShoppingListItem.objects.create(shopping_week=week, name="Basil")
    return SimpleNamespace(
        user=user,
        outsider=outsider,
        recipe=recipe,
        item=item,
        link=link,
        meal=meal,
        week=week,
        shopping_item=shopping_item,
    )
