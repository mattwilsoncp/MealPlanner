"""The contract of every JSON endpoint: who may call it, how, and what comes back.

To cover a new endpoint, add an ``Endpoint`` below. ``test_every_api_route_has_a_contract``
fails until that is done.
"""

import json
from datetime import date
from typing import Any, Callable, NamedTuple
from unittest.mock import patch

import pytest
from django.urls import get_resolver, reverse

from ratings.models import Rating

from .shapes import NoneType, assert_shape

RECIPE_FLAGS = {"id": int, "title": str, "leftover_worthy": bool}
SIDE_DISH = {
    "id": int,
    "recipe_id": (int, NoneType),
    "recipe_title": (str, NoneType),
    "custom_side": (str, NoneType),
    "order": int,
}
STOCK = {"id": int, "name": str, "quantity": (int, float), "unit": str}


class Endpoint(NamedTuple):
    name: str
    method: str
    shape: dict
    kwargs: Callable[[Any], dict] = lambda w: {}
    data: Callable[[Any], dict] = lambda w: {}
    as_json: bool = False
    status: int = 200
    # Set for endpoints that crash for anonymous visitors instead of redirecting.
    anonymous_bug: str = ""


def _recipe_pk(w):
    return {"pk": w.recipe.pk}


def _recipe_id(w):
    return {"recipe_id": w.recipe.pk}


def _rated_recipe(w):
    return {"recipe_pk": w.recipe.pk}


def _meal(w):
    return {"meal_id": w.meal.pk}


def _shopping_item(w):
    return {"item_id": w.shopping_item.pk}


# Endpoints addressed by the id of something that belongs to one household.
OWNED = (_recipe_pk, _recipe_id, _rated_recipe, _meal, _shopping_item)

NO_LOGIN_CHECK = "view has no login check, so request.user.household raises AttributeError (HTTP 500)"

ENDPOINTS = [
    # recipes
    Endpoint(
        "recipes:recipe_list_api",
        "get",
        {
            "recipes": [
                {
                    "id": int,
                    "title": str,
                    "description": str,
                    "photo_url": (str, NoneType),
                    "rating": (float, NoneType),
                    "tags": [str],
                    "needs_review": bool,
                    "on_hand_idea": bool,
                    "leftover_worthy": bool,
                    "created_at": str,
                }
            ]
        },
    ),
    Endpoint(
        "recipes:recipe_search_api",
        "get",
        {"recipes": [{"id": int, "title": str, "description": str, "photo_url": (str, NoneType)}]},
        data=lambda w: {"q": "tomato"},
    ),
    Endpoint(
        "recipes:recipe_detail_api",
        "get",
        {
            "id": int,
            "title": str,
            "description": str,
            "ingredients": [{"name": str, "quantity": str, "unit": str}],
            "instructions": [{"step": str, "step_number": int}],
        },
        kwargs=_recipe_pk,
    ),
    Endpoint(
        "recipes:recipe_toggle_review",
        "post",
        {"success": bool, "needs_review": bool, "recipe_id": int},
        kwargs=_recipe_pk,
    ),
    # ingredients, tags, ratings
    Endpoint("ingredients:ingredient_list_api", "get", {"ingredients": [{"id": int, "name": str}]}),
    Endpoint(
        "ingredients:ingredient_search_api",
        "get",
        {"ingredients": [{"id": int, "name": str}]},
        data=lambda w: {"q": "tom"},
    ),
    Endpoint("tags:tag_list_api", "get", {"tags": [{"id": int, "name": str, "color": str}]}),
    Endpoint(
        "tags:tag_create_api",
        "post",
        {"id": int, "name": str, "color": str, "created": bool},
        data=lambda w: {"name": "Quick"},
        as_json=True,
    ),
    Endpoint(
        "ratings:rating_get", "get", {"rating": NoneType}, kwargs=_rated_recipe
    ),
    Endpoint(
        "ratings:rating_create",
        "post",
        {"id": int, "score": int, "notes": str, "updated": bool},
        kwargs=_rated_recipe,
        data=lambda w: {"score": 4},
        as_json=True,
    ),
    # planner
    Endpoint(
        "meal_planner:api_meals",
        "get",
        {
            "meals": [
                {
                    "id": int,
                    "meal_date": str,
                    "meal_type": str,
                    "meal_type_display": str,
                    "recipe_id": (int, NoneType),
                    "recipe_title": (str, NoneType),
                    "custom_meal": (str, NoneType),
                    "notes": (str, NoneType),
                    "meal_rating": (int, NoneType),
                    "side_dishes": [SIDE_DISH],
                }
            ]
        },
        anonymous_bug=NO_LOGIN_CHECK,
    ),
    Endpoint(
        "meal_planner:api_side_dishes",
        "get",
        {"side_dishes": [SIDE_DISH]},
        kwargs=_meal,
        anonymous_bug=NO_LOGIN_CHECK,
    ),
    Endpoint(
        "meal_planner:api_recipe_select",
        "get",
        {"recipes": [{"id": int, "title": str, "avg_rating": (float, NoneType)}]},
    ),
    Endpoint(
        "meal_planner:api_recipes_expiring",
        "get",
        {
            "recipes": [
                {
                    "id": int,
                    "title": str,
                    "match_count": int,
                    "matched_ingredients": [
                        {
                            "name": str,
                            "quantity": str,
                            "unit": str,
                            "expiration_date": str,
                            "days_until_expiry": int,
                        }
                    ],
                }
            ]
        },
    ),
    Endpoint(
        "meal_planner:api_recipe_detail",
        "get",
        {
            "id": int,
            "title": str,
            "description": str,
            "ingredients": [{"name": str, "quantity": str, "unit": str}],
            "instructions": [{"step_number": int, "text": str}],
        },
        kwargs=_recipe_pk,
    ),
    Endpoint(
        "meal_planner:toggle_on_hand",
        "post",
        {"success": bool, "on_hand_idea": bool},
        kwargs=_recipe_id,
    ),
    Endpoint(
        "meal_planner:toggle_leftover",
        "post",
        {"success": bool, "leftover_worthy": bool},
        kwargs=_recipe_id,
    ),
    Endpoint(
        "meal_planner:api_on_hand_recipes",
        "get",
        {"recipes": [{**RECIPE_FLAGS, "on_hand_idea": bool}]},
    ),
    Endpoint("meal_planner:api_leftover_recipes", "get", {"recipes": [RECIPE_FLAGS]}),
    Endpoint(
        "meal_planner:rate_meal",
        "post",
        {"success": bool, "rating": int},
        kwargs=_meal,
        data=lambda w: {"rating": 5},
    ),
    Endpoint(
        "meal_planner:move_meal",
        "post",
        {"success": bool, "meal_id": int, "meal_date": str, "meal_type": str},
        kwargs=_meal,
        data=lambda w: {"meal_date": "2026-01-05", "meal_type": "lunch"},
    ),
    Endpoint(
        "meal_planner:add_on_hand_to_meal",
        "post",
        {"success": bool, "meal_id": int},
        data=lambda w: {"recipe_id": w.recipe.pk, "meal_date": "2026-01-05", "meal_type": "lunch"},
    ),
    # cooking
    Endpoint(
        "meal_planner:api_cooking_data",
        "get",
        {"ingredients": [STOCK], "inventory": [STOCK]},
        kwargs=_meal,
        anonymous_bug=NO_LOGIN_CHECK,
    ),
    Endpoint(
        "meal_planner:process_cooking",
        "post",
        {"success": bool, "updated_inventory": [STOCK]},
        kwargs=_meal,
        data=lambda w: {"used_ingredient_ids[]": [w.link.pk]},
    ),
    Endpoint(
        "meal_planner:toggle_ingredient_used",
        "post",
        {"success": bool, "is_used": bool},
        kwargs=_meal,
        data=lambda w: {"ingredient_link_id": w.link.pk, "is_used": "true"},
    ),
    # shopping
    Endpoint(
        "shopping:item_toggle", "post", {"success": bool, "checked": bool}, kwargs=_shopping_item
    ),
    Endpoint(
        "shopping:item_delete", "post", {"success": bool, "deleted": bool}, kwargs=_shopping_item
    ),
    Endpoint(
        "shopping:week_clear",
        "post",
        {"success": bool, "week_start": str, "cleared_count": int},
        data=lambda w: {"week_start": w.week.week_start.isoformat()},
        as_json=True,
    ),
    # inventory
    Endpoint(
        "inventory:inventory_quick_add",
        "post",
        {"id": int, "name": str, "quantity": str, "unit": str, "category": str, "location": str},
        data=lambda w: {
            "name": "Rice", "quantity": "1", "unit": "bag", "category": "pantry", "location": "pantry",
        },
        as_json=True,
        status=201,
    ),
    Endpoint(
        "inventory:inventory_assign_category_api",
        "post",
        {"ok": bool, "id": int, "name": str, "category": str, "previous_category": str},
        data=lambda w: {"item_id": w.item.pk, "category": "produce"},
    ),
    Endpoint(
        "inventory:barcode_create_api",
        "post",
        {"id": int, "name": str, "barcode": str, "category": str, "source": str},
        data=lambda w: {"title": "Beans", "barcode": "123456789012"},
        status=201,
    ),
]

# Same view as inventory_quick_add under a second URL, kept for old callers.
ALIASES = {"inventory:inventory_create_api": "inventory:inventory_quick_add"}

# Two response shapes, so it has its own tests below.
TESTED_SEPARATELY = {"inventory:barcode_lookup_api"}

by_name = pytest.mark.parametrize("endpoint", ENDPOINTS, ids=lambda e: e.name)


def call(client, endpoint, world, method=None):
    url = reverse(endpoint.name, kwargs=endpoint.kwargs(world))
    data = endpoint.data(world)
    if endpoint.as_json:
        return getattr(client, method or endpoint.method)(
            url, json.dumps(data), content_type="application/json"
        )
    return getattr(client, method or endpoint.method)(url, data)


@by_name
def test_success_status_and_shape(client, world, endpoint):
    client.force_login(world.user)
    response = call(client, endpoint, world)
    assert response.status_code == endpoint.status, response.content[:300]
    assert response["Content-Type"] == "application/json"
    assert_shape(response.json(), endpoint.shape)


@pytest.mark.parametrize(
    "endpoint",
    [
        pytest.param(
            e,
            id=e.name,
            marks=[pytest.mark.xfail(reason=e.anonymous_bug, raises=AttributeError, strict=True)]
            if e.anonymous_bug
            else [],
        )
        for e in ENDPOINTS
    ],
)
def test_anonymous_is_sent_to_login(client, world, endpoint):
    response = call(client, endpoint, world)
    assert response.status_code == 302
    assert response.url.startswith(reverse("login"))


@pytest.mark.parametrize(
    "endpoint",
    [
        e
        for e in ENDPOINTS
        if e.kwargs in OWNED
        # Echoes the caller's own input and never loads the meal.
        and e.name != "meal_planner:toggle_ingredient_used"
    ],
    ids=lambda e: e.name,
)
def test_other_household_gets_404(client, world, endpoint):
    client.force_login(world.outsider)
    assert call(client, endpoint, world).status_code == 404


@pytest.mark.parametrize(
    "endpoint", [e for e in ENDPOINTS if e.method == "post"], ids=lambda e: e.name
)
def test_get_is_not_allowed_on_write_endpoints(client, world, endpoint):
    client.force_login(world.user)
    url = reverse(endpoint.name, kwargs=endpoint.kwargs(world))
    assert client.get(url).status_code == 405


@pytest.mark.parametrize(
    "name, kwargs", [("tags:tag_create_api", {}), ("ratings:rating_create", {"recipe_pk": None})]
)
def test_malformed_json_is_a_400(client, world, name, kwargs):
    client.force_login(world.user)
    url = reverse(name, kwargs={key: world.recipe.pk for key in kwargs})
    response = client.post(url, "{not json", content_type="application/json")
    assert response.status_code == 400
    assert_shape(response.json(), {"error": str})


@pytest.mark.parametrize("score", [0, 6, None])
def test_rating_out_of_range_is_a_400(client, world, score):
    client.force_login(world.user)
    response = client.post(
        reverse("ratings:rating_create", args=[world.recipe.pk]),
        json.dumps({"score": score}),
        content_type="application/json",
    )
    assert response.status_code == 400
    assert_shape(response.json(), {"error": str})


@pytest.mark.xfail(
    raises=TypeError, strict=True, reason="a text score is compared with 1 and 5 before it is checked (HTTP 500)"
)
def test_rating_sent_as_text_is_a_400(client, world):
    client.force_login(world.user)
    response = client.post(
        reverse("ratings:rating_create", args=[world.recipe.pk]),
        json.dumps({"score": "4"}),
        content_type="application/json",
    )
    assert response.status_code == 400


@pytest.mark.xfail(
    raises=NameError, strict=True, reason="recipe_list_api uses an undefined name 'r' once any recipe has a rating (HTTP 500)"
)
def test_recipe_list_includes_the_average_rating(client, world):
    Rating.objects.create(recipe=world.recipe, user=world.user, score=4)
    client.force_login(world.user)
    response = client.get(reverse("recipes:recipe_list_api"))
    assert response.json()["recipes"][0]["rating"] == 4.0


def test_existing_rating_shape(client, world):
    Rating.objects.create(recipe=world.recipe, user=world.user, score=4)
    client.force_login(world.user)
    response = client.get(reverse("ratings:rating_get", args=[world.recipe.pk]))
    assert_shape(response.json(), {"id": int, "score": int, "notes": str})


def test_api_meals_only_returns_the_requested_dates(client, world):
    client.force_login(world.user)
    response = client.get(
        reverse("meal_planner:api_meals"), {"start": "2020-01-01", "end": "2020-01-07"}
    )
    assert response.json() == {"meals": []}
    assert world.meal.meal_date == date.today()


def test_barcode_lookup_local_shape(client, world):
    client.force_login(world.user)
    response = client.get(reverse("inventory:barcode_lookup_api"), {"barcode": world.item.barcode})
    assert response.status_code == 200
    body = response.json()
    assert body["source"] == "local"
    assert body["item"]["id"] == world.item.pk


@patch(
    "inventory.views.lookup_upc",
    return_value={"ok": False, "error": "upc_not_found", "message": "No product found."},
)
def test_barcode_lookup_not_found_shape(lookup, client, world):
    client.force_login(world.user)
    response = client.get(reverse("inventory:barcode_lookup_api"), {"barcode": "99999999"})
    assert_shape(response.json(), {"source": str, "error": str, "message": str})


def test_barcode_lookup_rejects_bad_barcodes_and_anonymous(client, world):
    url = reverse("inventory:barcode_lookup_api")
    assert client.get(url, {"barcode": "99999999"}).status_code == 302
    client.force_login(world.user)
    response = client.get(url, {"barcode": "abc"})
    assert response.status_code == 400
    assert_shape(response.json(), {"error": str, "message": str})


def _api_routes(patterns, prefix="", namespace=""):
    for pattern in patterns:
        route = prefix + str(pattern.pattern)
        if hasattr(pattern, "url_patterns"):
            if route != "admin/":
                inner = f"{pattern.namespace}:" if pattern.namespace else namespace
                yield from _api_routes(pattern.url_patterns, route, inner)
        elif "api/" in route:
            yield namespace + pattern.name


def test_every_api_route_has_a_contract():
    covered = {e.name for e in ENDPOINTS} | set(ALIASES) | TESTED_SEPARATELY
    routes = set(_api_routes(get_resolver().url_patterns))
    assert routes, "no API routes found, so this check is not looking in the right place"
    assert sorted(routes - covered) == [], "add an Endpoint for these routes"


@pytest.mark.parametrize("alias, original", ALIASES.items())
def test_alias_serves_the_same_view(alias, original):
    resolver = get_resolver()
    alias_view = resolver.resolve(reverse(alias)).func
    assert alias_view.view_class is resolver.resolve(reverse(original)).func.view_class
