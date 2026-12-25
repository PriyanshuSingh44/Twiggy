import asyncio

import pytest

from backend.app.agent import named_choices
from backend.app.agent.llm import understand
from backend.app.agent.parser import is_order_confirmation, parse, selection


@pytest.mark.parametrize(
    "phrase",
    [
        "confirm the order",
        "Yes, place it!",
        "please confirm my order",
        "go ahead",
        "OK, proceed with this order",
        "go ahead and place the order",
        "sure",
        "Yes please!",
        "haan, order kar do",
        "I confirm",
        "place my order now",
    ],
)
def test_typed_order_confirmation(phrase):
    assert is_order_confirmation(phrase)


@pytest.mark.parametrize(
    "phrase",
    [
        "don't confirm the order",
        "not yet",
        "confirm the order?",
        "can you confirm the order",
        "yes but make it two",
        "yes, if under 300",
        "please cancel my order",
        "go ahead without peanuts",
        "did you place it?",
    ],
)
def test_not_order_consent(phrase):
    assert not is_order_confirmation(phrase)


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


@pytest.mark.parametrize("phrase", ["something spicy", "something spicy too", "anything mild"])
def test_open_ended_spice_requests_browse_new_dishes(phrase):
    request = parse(phrase)
    assert request.action == "show" and not request.query and not request.cuisine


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


@pytest.mark.parametrize(
    "phrase",
    [
        "add the second one",
        "option number two",
        "please select the second dish",
        "add number 2 to my cart",
    ],
)
def test_spoken_choice(phrase):
    assert selection(phrase) == 2


@pytest.mark.parametrize(
    "phrase",
    [
        "get me a rasmali form the closest restorant",
        "order two rasmalai from the nearest restaurant",
        "order something from the closest place",
        "get me something sweet from the nearest restaurant",
    ],
)
def test_delegated_proximity(phrase):
    i = parse(phrase)
    assert i.sort == "nearest" and not i.restaurant
    assert i.action == "find" and i.choose_for_me


def test_browsing_and_delivery_time_are_distinct_from_proximity():
    i = parse("show me the closest restaurants for rasmalai")
    assert i.action == "show" and i.sort == "nearest" and not i.choose_for_me
    assert parse("order dosa from the fastest restaurant").sort == "fastest"


def test_spoken_name_and_variant():
    dish = dict(name="Masala Dosa (Regular)", restaurant="Cafe")
    assert named_choices("please add masala dosa regular to my basket", [dish]) == [dish]
    assert not named_choices("add masala dosa without butter", [dish])


@pytest.mark.parametrize(
    "phrase,expected",
    [
        ("order a reasmali fo rme", "rasmalai"),
        ("order a rasmali for me", "rasmalai"),
        ("get two ras malai under 400", "rasmalai"),
        ("show me rasmalai", "rasmalai"),
        ("order gulabjamun", "gulab jamun"),
        ("order a biriyani", "biryani"),
        ("show me panner tikka", "paneer tikka"),
    ],
)
def test_spoken_food_names(phrase, expected):
    assert parse(phrase).query == expected


def test_restaurant_reply_does_not_swallow_constraints():
    dish = dict(name="Rasmalai", restaurant="Dosa Junction 7")
    assert named_choices("from dosa junction please", [dish]) == [dish]
    assert not named_choices("dosa junction without dairy", [dish])
    request = parse("order two rasmali under 400 without dairy")
    assert request.quantity == 2 and request.max_total == 400
    assert request.exclude_allergens
