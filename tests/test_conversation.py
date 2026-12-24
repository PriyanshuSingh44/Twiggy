import asyncio

import pytest

from backend.app.agent import named_choices
from backend.app.agent.llm import understand
from backend.app.agent.parser import parse, selection


def test_dish_reference_preserves_variants_and_constraints():
    dishes = [
        dict(name="Fruit Custard (Large)", restaurant="Cafe East"),
        dict(name="Fruit Custard", restaurant="Cafe West"),
    ]
    assert named_choices("fruit custard", dishes) == dishes
    assert named_choices("add fruit custard from cafe west", dishes) == [dishes[1]]
    assert named_choices("fruit custard (large)", dishes) == [dishes[0]]
    assert not named_choices("fruit custard without milk", dishes)


@pytest.mark.parametrize("phrase", ["2", "the second one", "I'll take option 2", "choice #2"])
def test_select_exact_choice(phrase):
    assert selection(phrase) == 2


@pytest.mark.parametrize("phrase", ["2 dosas", "second one without dairy", "yes but make it two"])
def test_selection_never_swallows_constraints(phrase):
    assert selection(phrase) is None


def test_brief_request():
    request = parse(
        "Order something spicy under ₹300 that arrives in 30 minutes, no peanuts, I'm vegetarian"
    )
    assert request.action == "find" and request.diet == "veg"
    assert request.spice == 4 and request.max_total == 300 and request.max_eta == 30
    assert request.exclude_allergens == ["peanut"]


def test_separate_dish_and_restaurant_names():
    request = parse("show me gulab jamun from Dosa Junction 7")
    assert request.query == "gulab jamun" and request.restaurant == "dosa junction 7"


@pytest.mark.parametrize(
    "phrase", ["something sweet", "Any sweets?", "kuch meetha", "मिठाई", "कुछ मीठा"]
)
def test_sweet_cravings_browse_desserts(phrase):
    request = parse(phrase)
    assert request.action == "show" and request.cuisine == "desserts" and not request.query


def test_sweet_cravings_keep_constraints_and_distinguish_restaurants():
    request = parse("something sweet under ₹200 without peanuts")
    assert request.max_total == 200 and request.exclude_allergens == ["peanut"]
    assert parse("order something sweet").action == "find"
    assert parse("dosa from Sweet Corner 85").cuisine == ""
    assert parse("nothing sweet and sour").cuisine == ""
    assert parse("something nice").action == "clarify"


def test_hinglish_and_browsing():
    request = parse("Mujhe do dosa dikhao, 500 ke andar, bina moongfali")
    assert request.query == "dosa" and request.action == "show" and request.quantity == 2
    assert request.max_total == 500 and request.exclude_allergens == ["peanut"]
    request = parse("Do you have mild dosas from 4.5+ stars under ₹300?")
    assert request.quantity == 1 and request.min_rating == 4.5 and request.query == "dosa"
    assert request.max_spice == 2 and request.action == "show"


def test_local_only_overrides_model_configuration(monkeypatch):
    monkeypatch.setenv("GENIE_LOCAL_ONLY", "1")
    monkeypatch.setenv("OPENROUTER_API_KEY", "disabled-for-test")
    monkeypatch.setenv("OPENROUTER_MODEL", "test")
    local = parse("show me dosa")
    assert asyncio.run(understand("show me dosa", {}, "test", "chat", local)) is local
