"""
The plant finder: turns a short request into plant suggestions.

It looks for known words in English or Arabic and filters the catalogue by them.
The conversation lives in the visitor's session as small entries (the visitor's
text, or the id of a suggested plant) so it also fits in a cookie session.
"""

import json
import re

from django.db.models import Q

from .models import Plant

SESSION_KEY = "plant_finder"
MAX_MESSAGE_LENGTH = 200
MAX_HISTORY_SIZE = 2000  # Characters of JSON; browsers limit a cookie to 4 KB.
MAX_SUGGESTIONS = 30

# Words are matched after normalise(), so they are written here without hamza,
# taa marbuta or diacritics.
NEXT_WORDS = ["another", "second option", "next one", "next option", "خيار ثاني", "خيار اخر", "غيره"]

RULES = [
    (["indoor", "inside", "داخلي"], Q(category=Plant.CategoryChoices.INDOOR)),
    (["outdoor", "outside", "garden", "خارجي", "حديقه"], Q(category=Plant.CategoryChoices.OUTDOOR)),
    (["edible", "eat", "food", "cooking", "للاكل", "توكل", "للطبخ"], Q(is_edible=True)),
    (
        ["ornamental", "decorative", "flower", "زينه", "زهور", "ورد"],
        Q(category=Plant.CategoryChoices.ORNAMENTAL),
    ),
    (
        ["low watering", "low water", "little water", "rarely", "قليله الري", "قليل الري",
         "ري قليل", "ما تحتاج ري"],
        Q(watering__icontains="rare"),
    ),
    (
        ["low light", "dark room", "shade", "اضاءه منخفضه", "اضاءه خافته", "غرفه مظلمه", "ظل"],
        Q(light_requirement__icontains="low"),
    ),
    (
        ["bright", "sunny", "full sun", "sunlight", "اضاءه قويه", "مشمس", "شمس"],
        Q(light_requirement__icontains="bright") | Q(light_requirement__icontains="full sun"),
    ),
]


def normalise(text: str) -> str:
    """Lower-case the text and even out Arabic spelling variants."""
    text = re.sub("[ً-ْـ]", "", text.lower())
    text = re.sub("[أإآ]", "ا", text).replace("ة", "ه").replace("ؤ", "و")
    return " ".join(text.split())


def mentions(text: str, words: list[str]) -> bool:
    """Whether a word in `text` starts with one of `words`; "ال" may come before it."""
    return any(re.search(rf"\b(?:ال)?{re.escape(word)}", text) for word in words)


def search(text: str) -> list[int] | None:
    """Ids of matching plants, or None when the request has no word we know."""
    matched = [condition for words, condition in RULES if mentions(text, words)]
    if matched:
        plants = Plant.objects.all()
        for condition in matched:
            plants = plants.filter(condition)
        return list(plants.values_list("pk", flat=True)[:MAX_SUGGESTIONS])

    # No known word: perhaps the visitor typed the name of a plant.
    named = [
        pk
        for pk, name in Plant.objects.values_list("pk", "name")
        if re.search(rf"\b{re.escape(normalise(name))}\b", text)
    ]
    return named[:MAX_SUGGESTIONS] or None


def answer(session, message: str) -> None:
    """Add the visitor's message and our reply to the conversation."""
    state = session.get(SESSION_KEY, {})
    history = state.get("history", [])
    waiting = state.get("waiting", [])
    text = normalise(message)

    if mentions(text, NEXT_WORDS):
        nothing_left = "no_more"
    else:
        waiting = search(text)
        nothing_left = "unclear" if waiting is None else "no_match"
        waiting = waiting or []

    reply = {"reply": nothing_left}
    while waiting:
        pk, *waiting = waiting
        if Plant.objects.filter(pk=pk).exists():  # It may have been deleted since.
            reply = {"plant": pk}
            break

    history += [{"user": message[:MAX_MESSAGE_LENGTH]}, reply]
    while len(history) > 2 and len(json.dumps(history)) > MAX_HISTORY_SIZE:
        history = history[2:]
    session[SESSION_KEY] = {"history": history, "waiting": waiting}


def conversation(session) -> list[dict]:
    """The conversation so far, with plant ids replaced by plants."""
    history = session.get(SESSION_KEY, {}).get("history", [])
    plants = Plant.objects.in_bulk([entry["plant"] for entry in history if "plant" in entry])
    return [
        {**entry, "plant": plants.get(entry["plant"])} if "plant" in entry else entry
        for entry in history
    ]


def reset(session) -> None:
    session.pop(SESSION_KEY, None)
