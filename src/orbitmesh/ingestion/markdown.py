"""Generic Markdown section parsing without product-specific rules."""

from __future__ import annotations

import re

from orbitmesh.ingestion.models import MarkdownSection


HEADING = re.compile(r"^\s{0,3}(#{1,6})\s+(.+?)\s*$")
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")


def parse_markdown(text: str, root_heading: str = "Document") -> tuple[MarkdownSection, ...]:
    """Return ordered content sections while retaining raw Markdown blocks."""
    sections: list[MarkdownSection] = []
    hierarchy = [root_heading.strip() or "Document"]
    content_lines: list[str] = []
    open_fence: str | None = None

    def flush() -> None:
        blocks = _split_blocks(content_lines)
        if blocks:
            sections.append(MarkdownSection(tuple(hierarchy), blocks))
        content_lines.clear()

    for line in text.splitlines():
        fence = FENCE.match(line)
        if open_fence is not None:
            content_lines.append(line)
            if _closes_fence(line, open_fence):
                open_fence = None
            continue
        if fence:
            open_fence = fence.group(1)
            content_lines.append(line)
            continue
        heading = HEADING.match(line)
        if heading:
            flush()
            level = len(heading.group(1))
            title = re.sub(r"\s+#+\s*$", "", heading.group(2)).strip()
            hierarchy[:] = hierarchy[: level - 1]
            hierarchy.append(title)
            continue
        content_lines.append(line)
    flush()
    return tuple(sections)


def _split_blocks(lines: list[str]) -> tuple[str, ...]:
    blocks: list[str] = []
    current: list[str] = []
    open_fence: str | None = None
    for line in lines:
        fence = FENCE.match(line)
        if open_fence is not None:
            if _closes_fence(line, open_fence):
                open_fence = None
            current.append(line)
            continue
        if fence:
            open_fence = fence.group(1)
            current.append(line)
            continue
        if not line.strip() and open_fence is None:
            if current:
                blocks.append("\n".join(current))
                current = []
            continue
        current.append(line)
    if current:
        blocks.append("\n".join(current))
    return tuple(block for block in blocks if block.strip())


def _closes_fence(line: str, opening_marker: str) -> bool:
    """Apply Markdown's same-character, at-least-opening-length close rule."""
    stripped = line.lstrip(" ")
    if len(line) - len(stripped) > 3:
        return False
    marker = re.match(rf"{re.escape(opening_marker[0])}+", stripped)
    if marker is None or len(marker.group(0)) < len(opening_marker):
        return False
    return stripped[len(marker.group(0)) :].strip() == ""
