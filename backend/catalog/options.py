"""Product options: a choice the customer makes when ordering, e.g. "Cut: Uncut / Thin 14mm".

Agreed 08/12/2026 (like B2B Wave): one product, the customer picks an option before adding
it. The price is the same whatever is chosen (sizes with their own price are variants).

A product's options are stored on it as JSON:
    [{"name": "Cut", "choices": ["Uncut", "Thin 14mm", "Thick 20mm"]}]
Every option must be chosen. An order line keeps the choice as {"Cut": "Thin 14mm"}: a copy,
so old orders read the same if the options change later. The same product with different
choices makes separate lines.
"""

from django.core.exceptions import ValidationError

from common.errors import DomainError

MAX_OPTIONS = 3
MAX_CHOICES = 30
MAX_NAME = 40
MAX_CHOICE = 60

# An option chosen on an order: ((name, choice), ...) in the product's option order.
# A tuple, so it can be part of a dictionary key when lines are merged.
Chosen = tuple[tuple[str, str], ...]


class BadOptions(DomainError):
    code = "bad_options"
    default_message = "Choose an option for each product that has one."


def _text(value, limit: int, what: str) -> str:
    if not isinstance(value, str):
        raise ValidationError(f"{what} must be text.")
    value = " ".join(value.split())  # one line, single spaces
    if not value:
        raise ValidationError(f"{what} can't be empty.")
    if len(value) > limit:
        raise ValidationError(f"{what} can be up to {limit} characters.")
    return value


def clean_definition(value) -> list[dict]:
    """Check and tidy a product's options. Raises ValidationError with a clear message."""
    if value in (None, ""):
        return []
    if not isinstance(value, list):
        raise ValidationError("Options must be a list.")
    if len(value) > MAX_OPTIONS:
        raise ValidationError(f"Up to {MAX_OPTIONS} options per product.")
    cleaned, names = [], set()
    for option in value:
        if not isinstance(option, dict) or set(option) - {"name", "choices"}:
            raise ValidationError('Each option needs a "name" and "choices".')
        name = _text(option.get("name"), MAX_NAME, "An option's name")
        if name.lower() in names:
            raise ValidationError(f'Two options are called "{name}".')
        names.add(name.lower())
        raw = option.get("choices")
        if not isinstance(raw, list) or len(raw) < 2:
            raise ValidationError(f'"{name}" needs at least 2 choices.')
        if len(raw) > MAX_CHOICES:
            raise ValidationError(f'"{name}" can have up to {MAX_CHOICES} choices.')
        choices, seen = [], set()
        for choice in raw:
            choice = _text(choice, MAX_CHOICE, f'A choice for "{name}"')
            if choice.lower() in seen:
                raise ValidationError(f'"{choice}" is listed twice under "{name}".')
            seen.add(choice.lower())
            choices.append(choice)
        cleaned.append({"name": name, "choices": choices})
    return cleaned


def validate_definition(value) -> None:
    clean_definition(value)


def key(raw) -> Chosen:
    """A customer's choices as sent ({"Cut": "Thin"}) turned into a sortable, hashable key,
    before checking them against the product. Anything that isn't text is refused."""
    if raw in (None, ""):
        return ()
    if not isinstance(raw, dict) or len(raw) > MAX_OPTIONS:
        raise BadOptions("Options must be a short list of choices.")
    pairs = []
    for name, choice in raw.items():
        if not isinstance(name, str) or not isinstance(choice, str):
            raise BadOptions("Options must be text.")
        pairs.append((name[:MAX_NAME], choice[:MAX_CHOICE]))
    return tuple(sorted(pairs))


def check(definition: list[dict], chosen: Chosen) -> Chosen | None:
    """The customer's choices matched to the product's options (case doesn't matter), in the
    product's order and with its spelling. None if something is missing, extra or unknown."""
    given = {name.lower(): choice for name, choice in chosen}
    if len(given) != len(chosen) or len(given) != len(definition):
        return None
    result = []
    for option in definition:
        choice = given.get(option["name"].lower())
        if choice is None:
            return None
        match = next((c for c in option["choices"] if c.lower() == choice.lower()), None)
        if match is None:
            return None
        result.append((option["name"], match))
    return tuple(result)


def as_dict(chosen: Chosen) -> dict:
    return dict(chosen)


def from_dict(saved: dict | None) -> Chosen:
    """Choices as a key that ignores their order: used to tell lines apart and merge them."""
    return tuple(sorted((saved or {}).items()))


def label(saved: dict | None) -> str:
    """{"Cut": "Thin 14mm", "Bread": "White"} -> "Thin 14mm, White" for emails and exports."""
    return ", ".join((saved or {}).values())
