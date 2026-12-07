"""The page document rules: only known nodes, marks and attributes survive; links are checked."""

import importlib

import pytest
from django.core.exceptions import ValidationError

from pages.content import MAX_TEXT, clean_content, image_ids


def doc(*nodes):
    return {"type": "doc", "content": list(nodes)}


def text(value, *marks):
    node = {"type": "text", "text": value}
    if marks:
        node["marks"] = list(marks)
    return node


def para(*inline):
    return {"type": "paragraph", "content": list(inline)} if inline else {"type": "paragraph"}


def link(href):
    return {"type": "link", "attrs": {"href": href, "target": "_blank", "class": "x"}}


def item(*inline):
    return {"type": "listItem", "content": [para(*inline)]}


GOOD = doc(
    {"type": "heading", "attrs": {"level": 3, "id": "x"}, "content": [text("Our story")]},
    para(text("We bake "), text("overnight", {"type": "bold"}, {"type": "italic"})),
    para(),
    para(text("Line one"), {"type": "hardBreak"}, text("line two", {"type": "underline"})),
    {"type": "bulletList", "content": [item(text("Sourdough")), item(text("Rye"))]},
    {"type": "orderedList", "attrs": {"start": 3, "type": None}, "content": [item(text("Order"))]},
    {"type": "blockquote", "content": [para(text("Best bread in town"))]},
    {"type": "horizontalRule"},
    {"type": "photo", "attrs": {"image": 7, "alt": " Van ", "caption": "", "url": "/x.webp"}},
    {"type": "button", "attrs": {"label": "Apply", "link": "apply"}},
    {"type": "button", "attrs": {"label": "Delivery", "link": "/pages/delivery-info"}},
    para(text("Instagram", link("https://instagram.com/harbour"))),
    para(text("Email us", link("mailto:orders@harbour.com.au"))),
    para(text("Call", link("tel:02 9123 4567"))),
    para(text("Apply", link("/welcome#apply")), text(" or "), text("FAQ", link("/pages/faq"))),
)


def test_good_content_is_rebuilt_with_known_attributes_only():
    clean = clean_content(GOOD)
    nodes = clean["content"]
    assert nodes[0]["attrs"] == {"level": 3}  # "id" dropped
    assert nodes[2] == {"type": "paragraph"}
    assert nodes[5]["attrs"] == {"start": 3}
    assert nodes[8]["attrs"] == {"image": 7, "alt": "Van", "caption": ""}  # url dropped
    assert nodes[11]["content"][0]["marks"] == [
        {"type": "link", "attrs": {"href": "https://instagram.com/harbour"}}  # target, class gone
    ]
    assert image_ids(clean) == {7}


def test_cleaning_twice_changes_nothing():
    once = clean_content(GOOD)
    assert clean_content(once) == once


def test_levels_and_starts_fall_back_to_safe_values():
    clean = clean_content(
        doc(
            {"type": "heading", "attrs": {"level": 1}, "content": [text("Big")]},
            {"type": "orderedList", "attrs": {"start": "1;drop"}, "content": [item(text("x"))]},
        )
    )
    assert clean["content"][0]["attrs"] == {"level": 2}
    assert clean["content"][1]["attrs"] == {"start": 1}


@pytest.mark.parametrize(
    "bad",
    [
        None,
        [],
        {"type": "paragraph"},
        doc({"type": "html", "content": [text("<script>alert(1)</script>")]}),
        doc({"type": "codeBlock", "content": [text("x")]}),
        doc({"type": "image", "attrs": {"src": "https://evil.example/x.png"}}),
        doc(text("text straight in the document")),
        doc(para({"type": "image", "attrs": {"src": "x"}})),
        doc(para(text("x", {"type": "textStyle", "attrs": {"color": "red"}}))),
        doc(para(text(""))),
        doc(para({"type": "text", "text": 5})),
        doc({"type": "bulletList", "content": []}),
        doc({"type": "bulletList", "content": [para(text("not an item"))]}),
        doc({"type": "listItem", "content": [para(text("loose item"))]}),
        doc({"type": "blockquote", "content": []}),
        doc({"type": "horizontalRule", "content": [para(text("x"))]}),
        doc({"type": "photo", "attrs": {"image": None, "alt": "", "caption": ""}}),
        doc({"type": "photo", "attrs": {"image": True, "alt": "", "caption": ""}}),
        doc({"type": "photo", "attrs": {"image": 1, "alt": "x" * 201, "caption": ""}}),
        doc({"type": "button", "attrs": {"label": "", "link": "apply"}}),
        doc({"type": "button", "attrs": {"label": "Go", "link": "https://evil.example"}}),
        doc({"type": "button", "attrs": {"label": "Go", "link": "/admin"}}),
        doc({"type": "button", "attrs": {"label": "x" * 41, "link": "apply"}}),
        doc({"type": "button", "attrs": {"label": "Go"}}),
    ],
)
def test_bad_content_is_refused(bad):
    with pytest.raises(ValidationError):
        clean_content(bad)


@pytest.mark.parametrize(
    "href",
    [
        "javascript:alert(1)",
        "JavaScript:alert(1)",
        " javascript:alert(1)",
        "java\tscript:alert(1)",
        "data:text/html,<script>alert(1)</script>",
        "vbscript:msgbox(1)",
        "http://plain-http.example.com",  # https only
        "//evil.example",
        "https://",
        "https://localhost",
        "https://user:pass@evil.example",
        "https://evil.example/a b",
        "/admin",
        "/pages/../admin",
        "mailto:",
        "mailto:not an email",
        "tel:call-me",
        "file:///etc/passwd",
        "https://x.example/" + "a" * 2000,
        None,
    ],
)
def test_bad_links_are_refused(href):
    with pytest.raises(ValidationError):
        clean_content(doc(para(text("x", link(href)))))


def test_too_much_text_is_refused():
    with pytest.raises(ValidationError):
        clean_content(doc(para(text("a" * (MAX_TEXT + 1)))))


def test_too_deep_nesting_is_refused():
    node = para(text("x"))
    for _ in range(10):
        node = {"type": "blockquote", "content": [node]}
    with pytest.raises(ValidationError):
        clean_content(doc(node))


def test_old_blocks_convert_to_a_valid_document():
    migration = importlib.import_module("pages.migrations.0003_rich_text_content")
    converted = migration.blocks_to_doc(
        [
            {"type": "heading", "text": "Our story"},
            {"type": "paragraph", "text": "One van.\nThree cafés.\n\nNow twelve."},
            {"type": "list", "items": ["Sourdough", "Rye"]},
            {"type": "image", "image": 4, "alt": "Van", "caption": ""},
            {"type": "button", "label": "Apply", "link": "apply"},
        ]
    )
    clean = clean_content(converted)
    kinds = [n["type"] for n in clean["content"]]
    assert kinds == ["heading", "paragraph", "paragraph", "bulletList", "photo", "button"]
    assert clean["content"][1]["content"][1] == {"type": "hardBreak"}
    assert clean == converted


def test_blank_lines_at_the_start_and_end_are_dropped():
    clean = clean_content(
        doc(para(), para(text("Hi")), para(), para(text("There")), para(), para())
    )
    assert clean == doc(para(text("Hi")), para(), para(text("There")))
    assert clean_content(doc(para(), para())) == doc()
