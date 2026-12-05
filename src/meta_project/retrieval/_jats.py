"""PubMed Central's article XML (JATS) as Markdown: the text a person would read, tables as
pipe tables, and none of the reference list."""

import xml.etree.ElementTree as ElementTree
from collections.abc import Iterator

_BLOCKS = {"table-wrap", "fig", "list", "disp-quote", "boxed-text"}
"""Elements that are blocks of their own even when a paragraph holds them."""
_SKIPPED = {"ref-list", "ack", "fn-group", "glossary", "notes"}
"""Back matter that is not about the trial's data."""


class JatsError(ValueError):
    """The XML is not a JATS article."""


def render_jats(xml: bytes) -> str:
    try:
        article = ElementTree.fromstring(xml)
    except ElementTree.ParseError as error:
        raise JatsError(f"unreadable XML: {error}") from error
    if _local(article.tag) != "article":
        raise JatsError(f"not a JATS article: <{article.tag}>")
    _strip_namespaces(article)
    blocks: list[str] = []
    if (title := article.find("front/article-meta/title-group/article-title")) is not None:
        blocks.append(f"# {_inline(title)}")
    for abstract in article.iterfind("front/article-meta/abstract"):
        blocks.append("## Abstract")
        blocks += _children(abstract, depth=3)
    for part in ("body", "back", "floats-group"):
        if (element := article.find(part)) is not None:
            blocks += _children(element, depth=2)
    return "\n\n".join(block for block in blocks if block.strip()) + "\n"


def _children(parent: ElementTree.Element, depth: int) -> Iterator[str]:
    for child in parent:
        yield from _block(child, depth)


def _block(element: ElementTree.Element, depth: int) -> Iterator[str]:
    match element.tag:
        case tag if tag in _SKIPPED:
            return
        case "sec" | "app" | "app-group":
            if (title := element.find("title")) is not None:
                yield f"{'#' * min(depth, 6)} {_inline(title)}"
            yield from (b for c in element if c.tag != "title" for b in _block(c, depth + 1))
        case "p":
            yield _inline(element)
            for nested in _nested_blocks(element):
                yield from _block(nested, depth)
        case "table-wrap":
            yield from _table_wrap(element)
        case "fig":
            yield _caption(element)
        case "list":
            yield "\n".join(f"- {_inline(item)}" for item in element.iterfind("list-item"))
        case "title" | "label":
            return
        case _:
            yield from _children(element, depth)


def _nested_blocks(element: ElementTree.Element) -> Iterator[ElementTree.Element]:
    """The blocks a paragraph holds, such as a table, outside any other block."""
    for child in element:
        if child.tag in _BLOCKS:
            yield child
        else:
            yield from _nested_blocks(child)


def _table_wrap(wrap: ElementTree.Element) -> Iterator[str]:
    yield _caption(wrap)
    for table in wrap.iter("table"):
        head = [_cells(row) for row in table.iterfind("thead/tr")]
        body = [
            _cells(row) for path in ("tbody/tr", "tr", "tfoot/tr") for row in table.iterfind(path)
        ]
        rows = [*head, *body]
        if not rows:
            continue
        lines = [_row(cells) for cells in rows]
        if head:
            lines.insert(len(head), _row(["---"] * len(head[-1])))
        yield "\n".join(lines)
    if (foot := wrap.find("table-wrap-foot")) is not None:
        yield _inline(foot)


def _caption(element: ElementTree.Element) -> str:
    parts = [_inline(label)] if (label := element.find("label")) is not None else []
    if (caption := element.find("caption")) is not None:
        parts += [_inline(c) for c in caption]
    text = ""
    for part in filter(None, parts):  # "Table 2" + "Outcomes" -> "Table 2. Outcomes"
        if text:
            text += " " if text.endswith((".", ":", "?", "!")) else ". "
        text += part
    return text


def _cells(row: ElementTree.Element) -> list[str]:
    return [_inline(cell).replace("|", "\\|") for cell in row if cell.tag in ("th", "td")]


def _row(cells: list[str]) -> str:
    return f"| {' | '.join(cells)} |"


def _inline(element: ElementTree.Element) -> str:
    """The element's text on one line: citations dropped, superscripts marked with `^` so
    a footnote mark never runs into a number, and nested blocks left to `_block`."""
    return " ".join("".join(_text(element)).split())


def _text(element: ElementTree.Element) -> Iterator[str]:
    if element.tag == "sup":
        yield f"^{''.join(element.itertext()).strip()}"
    else:
        yield element.text or ""
        for child in element:
            if not (child.tag in _BLOCKS or _is_citation(child)):
                yield from _text(child)
            yield child.tail or ""


def _is_citation(element: ElementTree.Element) -> bool:
    return element.tag == "xref" and element.get("ref-type") == "bibr"


def _strip_namespaces(root: ElementTree.Element) -> None:
    for element in root.iter():
        element.tag = _local(element.tag)


def _local(tag: str) -> str:
    return tag.rpartition("}")[2]
