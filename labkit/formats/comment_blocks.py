"""comment_blocks — the generated blocks a report carries as HTML comments.

A block of KIND opens with `<!-- labkit KIND` on a line of its own, holds
a TOML head up to `-->`, then its body, and closes with `<!-- /labkit
KIND -->`:

    <!-- labkit discussed
    protocol = "experiments/01-x/PROTOCOL-x.md"
    run = "2026-10-27T10-00-00_ab12"
    why = "…"
    -->
    Run 2026-10-27T10-00-00_ab12 — discussed, not reported: …
    <!-- /labkit discussed -->

The discussion and reported-through blocks (`checks.report_blocks`) and
the handover block (`handovers`) are its kinds; `head_table` reads a head's
TOML, and each kind checks its own keys. One
scanner and one in-place writer for both, so the two kinds cannot drift
apart.

A document that shows a block as an example marks it as one: the example
opens with a line that starts `<!-- labkit example KIND` — written
`<!-- labkit example KIND -->`; anything may follow KIND — and closes
with `<!-- /labkit example KIND -->` (`example_lines`). Nothing between is read — no block,
no run id, no number. Every other block line is read wherever it stands,
inside a Markdown code block too: whether a block counts never depends on
the text around it.
"""

from __future__ import annotations

import re
import tomllib
from collections.abc import Callable
from typing import Any
from dataclasses import dataclass

HEAD_END = "-->"

#: the opening line of any labkit block — a result block
#: (`<!-- labkit result: …`) as well as a comment block of every KIND
BLOCK_OPEN = re.compile(r"^<!-- labkit (?P<kind>[\w-]+)")


class CommentBlockError(ValueError):
    """A block of a report that does not read; the message names the line."""


def head_table(head: list[str], at: int, name: str) -> dict[str, Any]:
    """The TOML HEAD of the NAME opened at line AT, as `tomllib` reads it; which keys
    it must hold is the kind's own check. Raises CommentBlockError naming
    the line when the head is not TOML."""
    try:
        return tomllib.loads("\n".join(head))
    except tomllib.TOMLDecodeError as exc:
        raise CommentBlockError(
            f"line {at}: the {name}'s head is not TOML: {exc}"
        ) from exc


def opener(kind: str) -> str:
    """The line that opens a block of KIND."""
    return f"<!-- labkit {kind}"


def closer(kind: str) -> str:
    """The line that closes a block of KIND."""
    return f"<!-- /labkit {kind} -->"


#: the start of an example's opening line, and of its closing line
EXAMPLE_START = "<!-- labkit example"
EXAMPLE_END_START = "<!-- /labkit example"
#: an example's opening line: it starts `<!-- labkit example KIND`, and
#: anything may follow KIND (written `<!-- labkit example KIND -->`)
EXAMPLE_OPEN = re.compile(r"^<!-- labkit example (?P<kind>[\w-]+)")


def example_closer(kind: str) -> str:
    """The line that closes an example of a block of KIND."""
    return f"<!-- /labkit example {kind} -->"


def example_lines(lines: list[str]) -> set[int]:
    """The 0-based indexes of every line of an example in LINES, from its
    opening line (`EXAMPLE_OPEN`) to its closing line (`example_closer` of
    the same kind), both included. The one walk that tells an example from
    a block, for every block reader and for the run ids and numbers a
    report states.

    Raises CommentBlockError naming the line on an opening line without a
    kind, a closing line without an opening one, an example opening inside
    another, and an example never closed: an example that does not read
    hides nothing, so no line after it is taken out of the checks."""
    out: set[int] = set()
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        if line.startswith(EXAMPLE_END_START):
            raise CommentBlockError(f"line {i + 1}: {line} closes no example")
        if not line.startswith(EXAMPLE_START):
            i += 1
            continue
        m = EXAMPLE_OPEN.match(line)
        if m is None:
            raise CommentBlockError(
                f"line {i + 1}: an example opens with {EXAMPLE_START} KIND, "
                f"the kind of the block it shows (result, discussed, …)"
            )
        close = example_closer(m.group("kind"))
        j = i + 1
        while j < len(lines) and lines[j].strip() != close:
            if lines[j].strip().startswith(EXAMPLE_START):
                raise CommentBlockError(
                    f"line {j + 1}: an example opens inside the one opened at "
                    f"line {i + 1}"
                )
            j += 1
        if j >= len(lines):
            raise CommentBlockError(
                f"line {i + 1}: the example opened there is never closed ({close})"
            )
        out.update(range(i, j + 1))
        i = j + 1
    return out


def refuse_misread_openers(
    lines: list[str], shown: set[int], kind: str, name: str
) -> None:
    """Raise CommentBlockError at the first line of LINES outside the
    examples SHOWN (`example_lines`) that starts a block of KIND
    (`BLOCK_OPEN`) but is not its opening line alone: the reader would
    pass it by as prose. NAME is how the sentence calls the block."""
    for i, raw in enumerate(lines):
        line = raw.strip()
        m = BLOCK_OPEN.match(line)
        if i not in shown and m and m.group("kind") == kind and line != opener(kind):
            raise CommentBlockError(
                f"line {i + 1}: a {name} opens with {opener(kind)} alone on its line"
            )


@dataclass(frozen=True)
class CommentBlock:
    """One block as it stands: its HEAD lines (between the opening line and
    `-->`), its BODY lines (between `-->` and the closing line), FIRST the
    opening and LAST the closing line (1-based), LINES from opening to
    closing."""

    head: list[str]
    body: list[str]
    first: int
    last: int
    lines: list[str]


def comment_blocks(
    text: str,
    kind: str,
    name: str,
    check_head: Callable[[list[str], int], object] | None = None,
) -> list[CommentBlock]:
    """Every block of KIND in TEXT, in order; NAME is how a sentence calls
    it ("discussion block"). An opening or closing line inside an example
    is no marker (`example_lines`); everywhere else it is, inside a
    Markdown code block too.
    CHECK_HEAD(head lines, opening line) runs on each head as soon as it is
    read, before the body — its own error then comes first.

    Raises CommentBlockError naming the line on an example that does not
    read (`example_lines`), an opening line of KIND
    with more on it, a closing line without an opening one, a head never closed by `-->` on a line of its
    own, a block opening inside another, a block never closed."""
    open_, close = opener(kind), closer(kind)
    out: list[CommentBlock] = []
    lines = text.split("\n")
    shown = example_lines(lines)
    refuse_misread_openers(lines, shown, kind, name)
    n = 0
    while n < len(lines):
        line = lines[n].strip()
        n += 1
        if n - 1 in shown or line not in (open_, close):
            continue
        if line == close:
            raise CommentBlockError(f"line {n}: {close} closes no {name}")
        first = n
        while n < len(lines) and lines[n].strip() not in (HEAD_END, open_, close):
            n += 1
        if n >= len(lines) or lines[n].strip() != HEAD_END:
            raise CommentBlockError(
                f"line {first}: the {name}'s head is never closed "
                f"({HEAD_END} on a line of its own)"
            )
        head = lines[first:n]
        if check_head is not None:
            check_head(head, first)
        n += 1
        start = n
        while n < len(lines) and lines[n].strip() != close:
            if lines[n].strip() == open_:
                raise CommentBlockError(
                    f"line {n + 1}: a {name} opens inside the one opened at line "
                    f"{first}"
                )
            n += 1
        if n >= len(lines):
            raise CommentBlockError(
                f"line {first}: the {name} opened there is never closed ({close})"
            )
        body = lines[start:n]
        n += 1
        out.append(CommentBlock(head, body, first, n, lines[first - 1 : n]))
    return out


def with_comment_block(
    text: str,
    new: list[str],
    found: list[CommentBlock],
    same: Callable[[CommentBlock], bool],
    twice: Callable[[list[CommentBlock]], str],
) -> str:
    """TEXT with the block NEW (its lines, opening to closing): the one of
    FOUND (TEXT's blocks of that kind) for which SAME holds replaced in
    place, or NEW appended at the end after one blank line; every other
    line stays. Raises CommentBlockError with TWICE(the matches) when more
    than one matches."""
    matches = [b for b in found if same(b)]
    if len(matches) > 1:
        raise CommentBlockError(twice(matches))
    lines = text.split("\n")
    if not matches:
        while lines and lines[-1] == "":
            lines.pop()
        return "\n".join([*lines, "", *new, ""])
    (b,) = matches
    lines[b.first - 1 : b.last] = new
    return "\n".join(lines)
