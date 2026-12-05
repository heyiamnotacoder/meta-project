"""PubMed Central's article XML (JATS) as Markdown: the text a person would read, tables as
pipe tables, and none of the reference list."""

import xml.etree.ElementTree as ElementTree
from collections.abc import Iterator

_BLOCKS = {"table-wrap", "fig", "list", "disp-quote", "boxed-text"}
"""Elements that are blocks of their own even when a paragraph holds them."""
_SKIPPED = {"ref-list", "ack", "fn-group", "glossary", "notes"}
"""Back matter that is not about the trial's data."""
_SPACED = {"p", "label", "title", "fn", "list-item", "break", "caption"}
"""Elements whose text is a separate run, so it never runs into the next one."""
_MAX_SPAN = 50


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
            yield _list(element, indent=0)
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


def _list(element: ElementTree.Element, indent: int) -> str:
    lines: list[str] = []
    for item in element.iterfind("list-item"):
        lines.append(f"{' ' * indent}- {_inline(item)}")
        for nested in _nested_blocks(item):
            if nested.tag == "list":
                lines.append(_list(nested, indent + 2))
            else:
                lines += _block(nested, depth=6)
    return "\n".join(lines)


def _table_wrap(wrap: ElementTree.Element) -> Iterator[str]:
    yield _caption(wrap)
    for table in wrap.iter("table"):
        head = table.findall("thead/tr")
        body = [row for path in ("tbody/tr", "tr", "tfoot/tr") for row in table.iterfind(path)]
        if not (grid := _grid([*head, *body])):
            continue
        lines = [_row(cells) for cells in grid]
        if head:
            lines.insert(len(head), _row(["---"] * len(grid[0])))
        yield "\n".join(lines)
    if (foot := wrap.find("table-wrap-foot")) is not None:
        notes = foot.findall(".//fn")
        yield "\n".join(_inline(fn) for fn in notes) if notes else _inline(foot)


def _grid(rows: list[ElementTree.Element]) -> list[list[str]]:
    """The table's rows with merged cells repeated into every row and column they span,
    so each value sits under its own column heading."""
    grid: list[list[str]] = []
    spanning: dict[int, tuple[str, int]] = {}  # column -> (text, rows it still covers)
    for row in rows:
        cells = [c for c in row if c.tag in ("th", "td")]
        line: list[str] = []
        while cells or any(column >= len(line) for column in spanning):
            column = len(line)
            if column in spanning:
                text, rows_left = spanning.pop(column)
                if rows_left > 1:
                    spanning[column] = (text, rows_left - 1)
                line.append(text)
            elif not cells:
                line.append("")  # a gap before a column that a cell above spans
            else:
                cell = cells.pop(0)
                text = _inline(cell).replace("|", "\\|")
                for _ in range(_span(cell, "colspan")):
                    if (rows_down := _span(cell, "rowspan")) > 1:
                        spanning[len(line)] = (text, rows_down - 1)
                    line.append(text)
        grid.append(line)
    width = max((len(line) for line in grid), default=0)
    return [line + [""] * (width - len(line)) for line in grid if line]


def _span(cell: ElementTree.Element, attribute: str) -> int:
    try:
        return min(max(int(cell.get(attribute, "1")), 1), _MAX_SPAN)
    except ValueError:
        return 1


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
            if child.tag in _SPACED:
                yield " "
            yield child.tail or ""


def _is_citation(element: ElementTree.Element) -> bool:
    return element.tag == "xref" and element.get("ref-type") == "bibr"


def _strip_namespaces(root: ElementTree.Element) -> None:
    for element in root.iter():
        element.tag = _local(element.tag)


def _local(tag: str) -> str:
    return tag.rpartition("}")[2]
