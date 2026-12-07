"""A page's content: rich text with headings, quotes, photos and buttons (common/richtext.py).

{"type": "doc", "content": [
    {"type": "heading", "attrs": {"level": 2},
     "content": [{"type": "text", "text": "Our story"}]},
    {"type": "photo", "attrs": {"image": 12, "alt": "Our van", "caption": ""}},
    {"type": "button", "attrs": {"label": "Apply now", "link": "apply"}}]}
"""

from common.richtext import PAGE, SLUG_PATTERN, clean, empty_doc, walk

__all__ = [
    "SLUG_PATTERN",
    "MAX_TEXT",
    "clean_content",
    "empty_doc",
    "image_ids",
    "validate_content",
]

MAX_TEXT = PAGE.max_text


def clean_content(value) -> dict:
    return clean(value, PAGE)


def validate_content(value) -> None:
    clean(value, PAGE)


def image_ids(content: dict) -> set[int]:
    return {n["attrs"]["image"] for n in walk(content) if n["type"] == "photo"}
