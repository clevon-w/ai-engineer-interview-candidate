"""Deterministic section-aware chunking with a 1,500-character soft budget."""

from __future__ import annotations

import hashlib
import re
import uuid

from orbitmesh.ingestion.models import (
    Chunk,
    MarkdownSection,
    SourceMetadata,
    SourceRecord,
)


SOFT_CHARACTER_BUDGET = 1500
CHUNK_NAMESPACE = uuid.UUID("f6432b92-c8c4-5f87-89eb-43c103ee8c8d")
WARNING = re.compile(r"(?i)\b(?:warning|caution|important|do not|never)\b")
FORWARD_WARNING = re.compile(r"(?i)\b(?:next|below|follow(?:ing|s)|before)\b")
LIST_ITEM = re.compile(r"(?m)^\s*(?:[-+*]|\d+[.)])\s+")
TABLE_SEPARATOR_CELL = re.compile(r"^:?-{3,}:?$")


def chunk_source(
    source: SourceRecord,
    metadata: SourceMetadata,
    sections: tuple[MarkdownSection, ...],
) -> tuple[Chunk, ...]:
    """Convert ordered Markdown sections into stable retrieval chunks."""
    pending: list[tuple[str, tuple[str, ...], str]] = []
    for section in sections:
        locator = " > ".join(section.heading_path)
        context = f"Title: {source.title}\nSection: {locator}"
        groups = _atomic_groups(section.blocks)
        expanded: list[str] = []
        for group in groups:
            if len(context) + len(group) + 2 <= SOFT_CHARACTER_BUDGET:
                expanded.append(group)
            elif _must_remain_whole(group):
                expanded.append(group)
            else:
                expanded.extend(
                    _split_prose(group, SOFT_CHARACTER_BUDGET - len(context) - 2)
                )

        current: list[str] = []
        for group in expanded:
            candidate = "\n\n".join([*current, group])
            if current and len(context) + len(candidate) + 2 > SOFT_CHARACTER_BUDGET:
                pending.append(("\n\n".join(current), section.heading_path, locator))
                current = [group]
            else:
                current.append(group)
        if current:
            pending.append(("\n\n".join(current), section.heading_path, locator))

    chunks: list[Chunk] = []
    for order, (body, heading_path, locator) in enumerate(pending):
        text = f"Title: {source.title}\nSection: {locator}\n\n{body}"
        if not body.strip():
            continue
        digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
        point_id = str(
            uuid.uuid5(CHUNK_NAMESPACE, f"{source.source_id}:{order}:{digest}")
        )
        chunks.append(
            Chunk(
                point_id=point_id,
                text=text,
                heading_path=heading_path,
                locator=locator,
                order=order,
                digest=digest,
                metadata=metadata,
            )
        )
    return tuple(chunks)


def _atomic_groups(blocks: tuple[str, ...]) -> tuple[str, ...]:
    groups: list[str] = []
    index = 0
    while index < len(blocks):
        block = blocks[index]
        if not WARNING.search(block):
            groups.append(block)
            index += 1
            continue
        has_next = index + 1 < len(blocks)
        next_is_instruction = has_next and LIST_ITEM.search(blocks[index + 1])
        previous_is_instruction = bool(groups and LIST_ITEM.search(groups[-1]))
        prefer_next = has_next and (
            not groups
            or FORWARD_WARNING.search(block) is not None
            or (next_is_instruction and not previous_is_instruction)
        )
        if prefer_next:
            groups.append(f"{block}\n\n{blocks[index + 1]}")
            index += 2
        elif groups and has_next:
            previous = groups.pop()
            groups.append(f"{previous}\n\n{block}\n\n{blocks[index + 1]}")
            index += 2
        elif groups:
            previous = groups.pop()
            groups.append(f"{previous}\n\n{block}")
            index += 1
        elif has_next:
            groups.append(f"{block}\n\n{blocks[index + 1]}")
            index += 2
        else:
            groups.append(block)
            index += 1
    return tuple(groups)


def _must_remain_whole(block: str) -> bool:
    lines = block.splitlines()
    is_table = len(lines) > 1 and _is_table_header(lines[0], lines[1])
    return is_table or LIST_ITEM.search(block) is not None or WARNING.search(block) is not None


def _is_table_header(header: str, separator: str) -> bool:
    if "|" not in header or "|" not in separator:
        return False

    def cells(line: str) -> list[str]:
        content = line.strip()
        if content.startswith("|"):
            content = content[1:]
        if content.endswith("|"):
            content = content[:-1]
        return [cell.strip() for cell in content.split("|")]

    header_cells = cells(header)
    separator_cells = cells(separator)
    return (
        len(header_cells) >= 2
        and len(header_cells) == len(separator_cells)
        and all(TABLE_SEPARATOR_CELL.fullmatch(cell) for cell in separator_cells)
    )


def _split_prose(block: str, budget: int) -> tuple[str, ...]:
    budget = max(200, budget)
    units = re.split(r"(?<=[.!?])\s+|\n+", block)
    parts: list[str] = []
    current = ""
    for unit in (unit.strip() for unit in units if unit.strip()):
        if current and len(current) + len(unit) + 1 > budget:
            parts.append(current)
            current = unit
        elif len(unit) > budget and not current:
            for start in range(0, len(unit), budget):
                parts.append(unit[start : start + budget])
        else:
            current = f"{current} {unit}".strip()
    if current:
        parts.append(current)
    return tuple(parts)
