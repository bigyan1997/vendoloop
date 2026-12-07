"""Rich text written in the admin's editor (Tiptap), stored as JSON. Used by the wholesaler's
own pages (pages/content.py), product descriptions and the landing page's "About you".

We never store or show HTML. The editor saves a tree like:

    {"type": "doc", "content": [
        {"type": "paragraph", "content": [
            {"type": "text", "text": "Baked "},
            {"type": "text", "text": "overnight", "marks": [{"type": "bold"}]}]},
        {"type": "bulletList", "content": [{"type": "listItem", "content": [...]}]}]}

`clean()` rebuilds that tree from scratch for one `Profile` (what a place allows): only the
node types, marks and attributes listed survive, anything unknown is refused, and every link
is checked. The site draws it with React (portal/RichText.jsx), so text is always text.
"""

import re
from dataclasses import dataclass
from urllib.parse import urlsplit

from django.core.exceptions import ValidationError

SLUG_PATTERN = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
BUTTON_LINKS = {"apply", "login", "home"}
# Text links may also go to these places on the wholesaler's own site.
SITE_PATHS = {"/welcome", "/welcome#apply", "/login"}

MAX_NODES = 3000
MAX_DEPTH = 8  # lists inside lists inside quotes...
MAX_LINK = 2000

INLINE_PARENTS = {"paragraph", "heading"}
MARKS = {"bold", "italic", "underline", "link"}


@dataclass(frozen=True)
class Profile:
    """What one place allows: which nodes may sit inside which, and how much text."""

    name: str  # used in messages: "page", "description"...
    children: dict
    max_text: int


_FLOW = {"paragraph", "heading", "bulletList", "orderedList", "blockquote"}
PAGE = Profile(
    "page",
    {
        "doc": _FLOW | {"horizontalRule", "photo", "button"},
        "blockquote": _FLOW,
        "bulletList": {"listItem"},
        "orderedList": {"listItem"},
        "listItem": _FLOW,
    },
    max_text=30_000,
)
# Product descriptions and short sections: text, lists and links only.
_SIMPLE = {"paragraph", "bulletList", "orderedList"}
_SIMPLE_CHILDREN = {
    "doc": _SIMPLE,
    "bulletList": {"listItem"},
    "orderedList": {"listItem"},
    "listItem": _SIMPLE,
}


def simple(name: str, max_text: int) -> Profile:
    return Profile(name, _SIMPLE_CHILDREN, max_text)


EMAIL = re.compile(r"^[^@\s/<>\"']+@[^@\s/<>\"']+\.[^@\s/<>\"']+$")
PHONE = re.compile(r"^\+?[0-9][0-9 ()-]{2,24}$")


def empty_doc() -> dict:
    return {"type": "doc", "content": []}


def clean(value, profile: Profile) -> dict:
    """Check `value` strictly and return a rebuilt copy. Raises ValidationError."""
    if not isinstance(value, dict) or value.get("type") != "doc":
        raise ValidationError(f"The {profile.name} isn't in a format we recognise.")
    counter = {"nodes": 0, "text": 0, "profile": profile}
    doc = _node(value, "doc", counter, depth=0)
    # Blank lines at the start and end (the editor always keeps one at the end) are dropped,
    # so a text left empty is stored as empty and its section can be hidden.
    blocks = doc["content"]
    while blocks and blocks[0] == {"type": "paragraph"}:
        blocks.pop(0)
    while blocks and blocks[-1] == {"type": "paragraph"}:
        blocks.pop()
    return doc


def plain_text(doc: dict) -> str:
    """The words only, one line per paragraph or list item: for search, CSV and previews."""
    lines = []

    def block(node):
        if node["type"] in INLINE_PARENTS:
            parts = [c["text"] if c["type"] == "text" else "\n" for c in node.get("content", [])]
            lines.append("".join(parts))
        elif node["type"] == "button":
            lines.append(node["attrs"]["label"])
        else:
            for child in node.get("content", []):
                block(child)

    block(doc)
    return "\n".join(line.strip() for line in "\n".join(lines).split("\n") if line.strip())


def doc_from_text(text: str) -> dict:
    """Plain text (e.g. from a CSV file) -> a document: one paragraph per non-empty line."""
    paragraphs = [
        {"type": "paragraph", "content": [{"type": "text", "text": line.strip()}]}
        for line in (text or "").splitlines()
        if line.strip()
    ]
    return {"type": "doc", "content": paragraphs}


def walk(node: dict):
    """Every node in a (cleaned) document, top to bottom."""
    yield node
    for child in node.get("content", []):
        yield from walk(child)


def check_button_link(link: str) -> None:
    if link in BUTTON_LINKS or _page_path(link):
        return
    raise ValidationError("A button can link to Apply, Customer login, Home or one of your pages.")


def _node(node, kind: str, counter: dict, depth: int) -> dict:
    counter["nodes"] += 1
    if counter["nodes"] > MAX_NODES:
        raise ValidationError(f"This {counter['profile'].name} is too long.")
    if depth > MAX_DEPTH:
        raise ValidationError("Lists and quotes are nested too deeply.")
    out = {"type": kind}
    attrs = _attrs(node)

    if kind == "heading":
        level = attrs.get("level")
        out["attrs"] = {"level": level if level in (2, 3) else 2}
    elif kind == "orderedList":
        start = attrs.get("start", 1)
        ok = isinstance(start, int) and not isinstance(start, bool) and 1 <= start <= 9999
        out["attrs"] = {"start": start if ok else 1}
    elif kind == "photo":
        image = attrs.get("image")
        if not isinstance(image, int) or isinstance(image, bool):
            raise ValidationError("A photo is missing. Upload one or remove the empty photo.")
        out["attrs"] = {
            "image": image,
            "alt": _text(attrs.get("alt", ""), 200, "Photo description"),
            "caption": _text(attrs.get("caption", ""), 200, "Photo caption"),
        }
    elif kind == "button":
        label = _text(attrs.get("label", ""), 40, "Button text")
        if not label:
            raise ValidationError("A button needs some text.")
        link = attrs.get("link")
        if not isinstance(link, str):
            raise ValidationError("Choose where the button goes.")
        check_button_link(link)
        out["attrs"] = {"label": label, "link": link}

    content = node.get("content", [])
    if not isinstance(content, list):
        raise ValidationError("The text isn't in a format we recognise.")
    if kind in INLINE_PARENTS:
        children = [_inline(child, counter) for child in content]
        if children:
            out["content"] = children  # an empty paragraph has no "content" key
        return out
    if kind not in counter["profile"].children:
        if content:  # rules, photos and buttons hold nothing
            raise ValidationError("The text isn't in a format we recognise.")
        return out
    children = []
    for child in content:
        child_kind = child.get("type") if isinstance(child, dict) else None
        if child_kind not in counter["profile"].children[kind]:
            raise ValidationError(
                f"Something on the page isn't allowed here ({_name(child_kind)})."
            )
        children.append(_node(child, child_kind, counter, depth + 1))
    if kind in ("bulletList", "orderedList") and not children:
        raise ValidationError("A list needs at least one item.")
    if kind == "blockquote" and not children:
        raise ValidationError("A quote needs some text.")
    if kind == "listItem" and (not children or children[0]["type"] != "paragraph"):
        raise ValidationError("Each list item starts with some text.")
    out["content"] = children
    return out


def _inline(node, counter: dict) -> dict:
    counter["nodes"] += 1
    kind = node.get("type") if isinstance(node, dict) else None
    if kind == "hardBreak":
        return {"type": "hardBreak"}
    if kind != "text":
        raise ValidationError(f"Something on the page isn't allowed here ({_name(kind)}).")
    text = node.get("text")
    if not isinstance(text, str) or not text:
        raise ValidationError("The text isn't in a format we recognise.")
    counter["text"] += len(text)
    limit = counter["profile"].max_text
    if counter["text"] > limit:
        raise ValidationError(f"Keep the {counter['profile'].name} under {limit:,} characters.")
    out = {"type": "text", "text": text}
    marks = node.get("marks", [])
    if not isinstance(marks, list):
        raise ValidationError("The text isn't in a format we recognise.")
    clean, seen = [], set()
    for mark in marks:
        mkind = mark.get("type") if isinstance(mark, dict) else None
        if mkind not in MARKS:
            raise ValidationError(f"Text styling isn't allowed ({_name(mkind)}).")
        if mkind in seen:
            continue
        seen.add(mkind)
        if mkind == "link":
            clean.append({"type": "link", "attrs": {"href": clean_href(_attrs(mark).get("href"))}})
        else:
            clean.append({"type": mkind})
    if clean:
        out["marks"] = clean
    return out


def clean_href(href) -> str:
    """Links in text: https:// websites, email, phone, or a place on the wholesaler's site."""
    if not isinstance(href, str):
        raise ValidationError("A link is missing its address.")
    href = href.strip()
    if not href or len(href) > MAX_LINK or any(ord(c) < 32 or ord(c) == 127 for c in href):
        raise ValidationError("A link's address isn't valid.")
    if href in SITE_PATHS or _page_path(href):
        return href
    lower = href.lower()
    if lower.startswith("https://") and not any(c.isspace() for c in href):
        parts = urlsplit(href)
        if parts.hostname and "." in parts.hostname and not parts.username and not parts.password:
            return href
    elif lower.startswith("mailto:") and EMAIL.match(href[7:]):
        return href
    elif lower.startswith("tel:") and PHONE.match(href[4:]):
        return href
    raise ValidationError(
        f"“{href[:60]}” can't be used as a link. Use a web address starting with https://, "
        "an email address or a phone number."
    )


def _page_path(link: str) -> bool:
    return link.startswith("/pages/") and bool(SLUG_PATTERN.match(link.removeprefix("/pages/")))


def _attrs(node: dict) -> dict:
    attrs = node.get("attrs") or {}
    if not isinstance(attrs, dict):
        raise ValidationError("The text isn't in a format we recognise.")
    return attrs


def _text(value, limit: int, label: str) -> str:
    if value is None:
        value = ""
    if not isinstance(value, str):
        raise ValidationError(f"{label} must be text.")
    value = value.strip()
    if len(value) > limit:
        raise ValidationError(f"Keep {label.lower()} under {limit} characters.")
    return value


def _name(kind) -> str:
    return kind if isinstance(kind, str) and len(kind) < 40 and kind.isidentifier() else "unknown"
