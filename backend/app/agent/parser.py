import re
from difflib import get_close_matches

from ..guardrails import norm
from .llm import Intent

numbers = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "ten": 10, "ek": 1, "do": 2}

# Only correct distinctive food terms, never approximate allergens or consent.
_DISH_TERMS = (
    "rasmalai",
    "biryani",
    "paneer",
    "custard",
    "brownie",
    "paratha",
    "samosa",
    "dabeli",
    "bhature",
    "masala",
    "khichdi",
    "manchurian",
    "schezwan",
    "chocolate",
    "sandwich",
    "noodles",
    "makhani",
    "sambar",
    "chikki",
)


def dish_words(text):
    text = re.sub(r"\br[ae]+s[ -]*m[ae]l(?:a?i|ay|ee)s?\b", "rasmalai", text)
    text = re.sub(r"\b(?:biriyani|biryanee|briyani|biryaani)\b", "biryani", text)
    text = re.sub(r"\b(?:gulaab|gulab)[ -]*jamuns?\b", "gulab jamun", text)
    text = re.sub(r"\bdosai?\b", "dosa", text)
    for word in re.findall(r"[a-z]+", text):
        if len(word) >= 5 and word not in _DISH_TERMS:
            matches = get_close_matches(word, _DISH_TERMS, n=2, cutoff=0.82)
            if len(matches) == 1 and matches[0][0] == word[0]:
                word = matches[0]
        yield word


def selection(text):
    """Only resolve standalone references. Never discard extra constraints or edits."""
    match = re.fullmatch(
        r"(?:please )?(?:(?:i(?:'ll| will) take|i want|order|choose|take|pick|add|get|go with|select)\s+)?"
        r"(?:the )?(?:(?:option|choice) ?)?(?:number )?#?"
        r"(\d{1,3}|first|second|third|fourth|fifth|one|two|three|four|five)"
        r"(?: one| option| dish| item)?(?: to (?:my |the )?(?:basket|cart))?(?: please)?[.!]?",
        text.strip().lower(),
    )
    if not match:
        return None
    word = match[1]
    if word.isdigit():
        return int(word)
    if word in numbers:
        return numbers[word]
    return ["first", "second", "third", "fourth", "fifth"].index(word) + 1


def is_order_confirmation(text: str) -> bool:
    """Accept a complete affirmative reply, never a substring of an edit or question."""
    phrase = " ".join(text.casefold().split()).rstrip(".!")
    phrase = re.sub(r",\s*", " ", phrase).strip()
    assent = r"(?:yes|yep|yeah|sure|ok(?:ay)?|haan|han|जी हाँ|हाँ)"
    order = r"(?:(?:my|this|the|that|our) )?order"
    action = (
        r"(?:(?:please |pls )?(?:go ahead and )?"
        rf"(?:(?:confirm|place|submit) (?:it|{order})|confirm|order it|i confirm(?: {order})?|"
        rf"(?:go ahead|proceed)(?: with (?:it|{order}))?|"
        r"do it|looks good|(?:order|confirm|place|order confirm|order place) kar (?:do|dijiye)))"
    )
    return bool(
        re.fullmatch(
            rf"(?:{assent}(?: {action})?|{action})(?: please| pls| thanks| now)?",
            phrase,
        )
    )


def is_open_ended_spice_request(text, intent):
    return (
        (
            bool(re.search(r"\b(?:something|anything)\b", text.lower()))
            or text.lower().strip(" .!?") in {"spicy", "spicy too", "i want spicy", "show spicy"}
        )
        and not (intent.query or intent.restaurant or intent.cuisine)
        and (intent.spice is not None or intent.max_spice is not None)
    )


def parse(text):
    s = text.lower().strip().replace("non-veg", "nonveg").replace("non veg", "nonveg")
    s = re.sub(r"\b(?:moongfali|mungfali)\b", "peanut", s)
    s = re.sub(r"\b(?:kam teekha|kam tikha)\b", "mild", s)
    s = re.sub(r"\b(?:half an hour|half hour|aadha ghanta)\b", "30 minutes", s)
    s = re.sub(r"\b(?:veggie|shakahari|meat[ -]free|no meat)\b", "veg", s)

    def has(rx):
        return re.search(r"\b(?:" + rx + r")\b", s)

    i = Intent()
    if has("jain"):
        i.diet = "jain"
    elif has("veg|vegetarian|shakahari"):
        i.diet = "veg"
    elif has("eggetarian"):
        i.diet = "eggetarian"
    for x in re.findall(
        r"\b(?:tree[ _-]nuts?|nuts?|peanuts?|groundnuts?|dairy|milk|lactose|eggs?|shellfish|gluten|soya?|cashews?|almonds?|wheat|sesame|fish|walnuts?|pistachios?|prawns?|shrimp|crab)\b",
        s,
    ):
        if re.search(
            r"\b(?:no |without |allerg\w* |avoid |bina |exclude |can't eat |cannot eat )[^,.;]{0,35}\b"
            + x
            + r"\b|"
            + x
            + r"(?:[ -]free| allergy| intolerance| nahi| mat | se allergy)",
            s,
        ):
            i.exclude_allergens.append(norm(x))
    if m := re.search(
        r"(?:under|below|budget(?: of| is)?|within|up to|max|less than|₹|rs\.?)\s*₹?\s*"
        r"(\d+(?:,\d{3})*)(?!\d|\s*min)",
        s,
    ):
        i.max_total = int(m[1].replace(",", ""))
    elif m := re.search(r"(\d+)\s*(?:rupees|rs\b|rupaye|ke andar|se kam|tak\b)", s):
        i.max_total = int(m[1])
    if m := re.search(r"(\d+)\s*min", s):
        i.max_eta = int(m[1])
    if m := re.search(r"\b([1-5](?:\.\d)?)\s*(?:\+|stars?|and above|or higher)", s):
        i.min_rating = min(5.0, float(m[1]))
    if has("closest|nearest|near me|nearby|close to me|sabse paas"):
        i.sort = "nearest"
    elif has("cheap|cheapest|affordable|sasta|sabse sasta"):
        i.sort = "cheapest"
    elif has("fastest|quickest|asap|jaldi"):
        i.sort = "fastest"
    if has("mild|less spicy|not spicy|low spice|not too spicy|non spicy"):
        i.max_spice = 2
    elif has("spicy|hot|teekha|tikha"):
        i.spice = 4
    if m := has("north indian|south indian|chinese|seafood|desserts?|healthy|street food"):
        i.cuisine = m[0]
    if m := re.search(
        r"\b(?:make (?:it|that)|for|order|get|add|want|quantity|send|give me|mujhe)\s+"
        r"(\d+|one|two|three|four|five|ten|ek|do)\b(?!\s*(?:min|rs|rupees))"
        r"|^(\d+|one|two|three|four|five|ten|ek|do(?! you ))\b(?!\s*(?:min|rs|rupees|ke andar|se kam|tak|stars?)|[.+])",
        s,
    ):
        val = m[1] or m[2]
        i.quantity = min(100, max(1, int(val) if val.isdigit() else numbers[val]))
    # A ranking criterion is not a restaurant's name.
    s = re.sub(
        r"\b(?:from|form) (?:the )?(?:closest|nearest|nearby|fastest|cheapest|best rated|highest rated)\b",
        " ",
        s,
    )
    if m := re.search(
        r"from (?![1-5](?:\.\d)?\+? stars?)(.+?)(?:,|$| please| whatever| under | within | without )",
        s,
    ):
        i.restaurant = m[1]
        s = s[: m.start()] + s[m.end(1) :]
    # A craving is a request to browse. Exclude restaurant names and negated preferences.
    sweet = (
        not i.cuisine
        and re.search(r"(?<!\w)(?:sweets?|meetha|mitha|mithai|मीठा|मिठाई)(?!\w)", s)
        and not has(
            "not sweet|nothing sweet|no sweets?|without sweets?|sweet and sour|sweet corn|sweet potato"
        )
    )
    open_ended_spice = is_open_ended_spice_request(s, i)
    if sweet:
        i.cuisine = "desserts"
    if s:
        words = dish_words(s)
        food = [
            "paneer",
            "biryani",
            "chicken",
            "prawn",
            "curry",
            "rice",
            "fried",
            "egg",
            "dosa",
            "idli",
            "sambar",
            "masala",
            "butter",
            "thali",
            "chaat",
            "noodles",
            "pizza",
            "pasta",
            "burger",
            "salad",
            "roll",
            "dal",
            "rogan",
            "josh",
            "mutton",
            "crab",
            "fish",
            "lemon",
            "vegdum",
            "brownie",
            "gulab",
            "jamun",
            "rasmalai",
            "custard",
            "chikki",
            "peanut",
            "upma",
            "pav",
            "bhaji",
            "puri",
            "samosa",
            "quinoa",
            "vada",
            "chilli",
            "tikka",
            "khichdi",
            "paratha",
            "dabeli",
            "sprouts",
            "manchurian",
            "aloo",
            "bhel",
            "chettinad",
            "kathi",
            "chocolate",
            "chole",
            "bhature",
            "makhani",
            "fruit",
            "grilled",
            "bowl",
            "hyderabadi",
            "jeera",
            "kadai",
            "kung",
            "pao",
            "medu",
            "millet",
            "mysore",
            "pani",
            "rava",
            "schezwan",
            "hakka",
            "sandwich",
            "momo",
            "sushi",
            "coffee",
            "ice",
            "cream",
        ]
        i.query = " ".join(
            w.removesuffix("s") if w not in food else w
            for w in words
            if (w in food or w.removesuffix("s") in food) and norm(w) not in i.exclude_allergens
        )
    if has("track|status|where is my order|where's my order|order kaha"):
        i.action = "track"
    elif has("cancel"):
        i.action = "cancel"
    elif has("remove|delete"):
        i.action = "remove"
    elif (
        has("swap|replace|instead|make it less spicy|make it milder|make it mild")
        or s == "less spicy"
    ):
        i.action = "swap"
        if has("milder"):
            i.max_spice = 2
        if " for " in s or " with " in s:
            i.query = parse(re.split(" for | with ", s)[-1].replace("less spicy", "mild")).query
        else:
            i.query = ""
    elif has("make it|make that|quantity") and "quantity" in i.model_fields_set:
        i.action = "quantity"
    elif has("preview|checkout|check out"):
        i.action = "preview"
    elif (sweet or open_ended_spice) and not has("order|add|buy|send|get me|bring me"):
        i.action = "show"
    elif not has("order from") and has(
        "show|list|find|browse|menu|suggest|recommend|options|choices|dikhao|batao|what can i get|do you have|what do you have|what's available"
    ):
        i.action = "show"
    elif not any(
        [
            i.query,
            i.restaurant,
            i.min_rating,
            i.sort != "recommended",
            i.cuisine,
            i.spice,
            i.max_spice,
            i.max_eta,
            i.max_total,
            i.exclude_allergens,
            i.diet != "nonveg",
        ]
    ):
        i.action = "clarify"
    if i.action == "find":
        i.choose_for_me = bool(
            i.sort == "nearest"
            or (i.sort != "recommended" and has("order|get me|buy|send|bring|pick|choose"))
            or has("choose for me|pick for me|you choose|you decide|surprise me|any restaurant")
        )
    return i
