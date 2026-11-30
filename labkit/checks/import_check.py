"""import_check — code that determines the number and that no stamp sees.

The audit stamp follows `import` statements into `lib/` and `src/`
(`scope_sha`) and covers the files a promise's scope declares, with their
imports; it cannot follow a `sys.path` edit, `importlib`, `runpy` or
`exec`, a file the script loads from another area, or an import that
resolves to a repo file outside those roots (read by its first name only:
`tools.helper` resolves to `tools`). `stamp_coverage_findings`
names each such line as a WARNING (static evidence, LAB-019 The stamp
covers everything that determines the number). It resolves no computed
path — only a literal `AREA / "…"` path to a file the area's stamp covers
exempts a loader (`_loads_area_file`) — so it does not compare a loader, a
path into another area or an import with the declared scopes: a file loaded
that way and declared still gets its finding, whose way out says so. A
declared file is covered with the `lib/` and `src/` modules it imports
(`scope_sha.area_snapshot`), not with the files it reads at run time.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

from labkit.formats.gate import STATIC_EVIDENCE
from labkit.formats.gate import WARNING, GateFinding, coded

# the rule every finding of this module records: what the stamp must cover
from labkit.formats.gate import LAB_019
from labkit.formats.repo import shown
from labkit.formats.scope_sha import (
    LOCAL_ROOTS,
    SourceError,
    area_files,
    import_target,
    imported_repo_helpers,
    parse_source,
)
from labkit.checks.code_scan import unreadable_source

DYNAMIC_LOADERS = {
    "import_module",
    "spec_from_file_location",
    "run_path",
    "run_module",
    "__import__",
    "exec",
}


def _call_name(node: ast.Call) -> str:
    """The last name of what a call calls: `importlib.import_module(...)` → import_module."""
    f = node.func
    if isinstance(f, ast.Attribute):
        return f.attr
    if isinstance(f, ast.Name):
        return f.id
    return ""


def _is_sys_path(node: ast.AST | None) -> bool:
    """True for the expression `sys.path`."""
    return (
        isinstance(node, ast.Attribute)
        and node.attr == "path"
        and isinstance(node.value, ast.Name)
        and node.value.id == "sys"
    )


#: an area name inside a path string: `14-hotel`, `experiments/14-hotel/scripts/x.py`
#: an area name inside a path literal (`repo.AREA_NAME` is the name itself;
#: here it is searched for in a string, any number of digits)
AREA_IN_PATH = re.compile(r"(?:^|/)(\d+-[a-z0-9][a-z0-9-]*)(?:/|$)")


def _str_constants(node: ast.AST) -> set[str]:
    """Every string literal inside NODE."""
    return {
        n.value
        for n in ast.walk(node)
        if isinstance(n, ast.Constant) and isinstance(n.value, str)
    }


def _sys_path_target(node: ast.AST) -> ast.AST | None:
    """The expression a `sys.path.<method>(…)` call, `sys.path += …` or
    `sys.path[…] = …` adds — None when NODE is none of these."""
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
        if _is_sys_path(node.func.value) and node.args:
            return node.args[-1]
    if isinstance(node, ast.AugAssign) and _is_sys_path(node.target):
        return node.value
    if isinstance(node, ast.Assign) and any(
        _is_sys_path(t) or (isinstance(t, ast.Subscript) and _is_sys_path(t.value))
        for t in node.targets
    ):
        return node.value
    return None


def _import_findings(
    node: ast.Import | ast.ImportFrom,
    area: Path,
    repo: Path,
    where: str,
    fix: str,
) -> list[tuple[int, GateFinding]]:
    """The imports of NODE that resolve outside lib/ and src/, by their
    first name (`scope_sha.import_target`: `tools.helper` → `tools`), so
    the file an import loads is not known and not compared with the
    declared scopes; FIX is the way out to name."""
    names = (
        [a.name for a in node.names]
        if isinstance(node, ast.Import)
        else ([node.module] if node.module and not node.level else [])
    )
    out = []
    for name in names:
        found = import_target(name, area, repo)
        if found is not None:
            out.append(
                (
                    node.lineno,
                    coded(
                        WARNING,
                        f"{where}:{node.lineno}",
                        f"`{name}` resolves to {found.relative_to(repo)}, outside "
                        f"lib/ and src/ · the stamp does not follow this import; "
                        f"it covers the file the import loads only when a "
                        f"promise's scope declares it, and this check resolves "
                        f"the first name only, so it cannot tell whether one does",
                        rule=LAB_019,
                        fix=fix,
                        evidence_kind=STATIC_EVIDENCE,
                    ),
                )
            )
    return out


def _path_under_area(expr: ast.expr, area: Path) -> Path | None:
    """`AREA / "<folder>" / "<file>"` read as that path; None for any
    other expression (only literal parts after the area's own name)."""
    if isinstance(expr, ast.Name) and expr.id == "AREA":
        return area
    if (
        isinstance(expr, ast.BinOp)
        and isinstance(expr.op, ast.Div)
        and isinstance(expr.right, ast.Constant)
        and isinstance(expr.right.value, str)
    ):
        base = _path_under_area(expr.left, area)
        return base / expr.right.value if base is not None else None
    return None


def _loads_area_file(node: ast.Call, area: Path) -> bool:
    """Does this loader call name, as a literal path, a file the area's stamp
    covers already (`scope_sha.area_files`)? The stamped 02_analyze.py loads
    its own 01_measure.py so, and a fresh area must not start with a WARNING
    from labkit's own skeleton. A computed path stays a finding."""
    covered = {f.resolve() for f in area_files(area)}
    return any(
        (target := _path_under_area(arg, area)) is not None
        and target.resolve() in covered
        for arg in node.args
    )


def _coverage_in(
    path: Path, area: Path, repo: Path, own: bool
) -> list[tuple[int, GateFinding]]:
    """(line, finding) for one file — see stamp_coverage_findings. Dynamic
    loaders and foreign-area paths are read in the area's OWN files only: a
    shared helper's loader is parameterised by its caller, and reporting it
    for every area that imports the helper would be the same line forever."""
    fix = (
        "declare the file as a promise's scope (its declared_scope_sha then "
        "sees it) or copy it into the area"
    )
    # an import outside lib/ and src/: resolved by its first name only, so
    # whether a scope declares the file it loads is not seen either
    import_fix = (
        "check that a promise's scope declares the file this import loads "
        "(the stamp then covers it and the lib/ and src/ modules it imports); "
        "if not, declare it, move it to lib/ or src/, or copy it into the area"
    )
    # a loaded file or a path into another area: the check cannot see
    # whether a scope declares it (module docstring), so the way out says both
    loaded_fix = (
        "if no promise's scope declares the file, declare it (the stamp then "
        "covers it and the lib/ and src/ modules it imports) or copy it into "
        "the area; a declared file is covered, the files it reads at run time "
        "are not — record those as the run's inputs"
    )
    try:
        tree = parse_source(path)
    except SourceError:
        return []  # scope_sha raises on this file already; one loud place
    root = repo.resolve()
    where = shown(path, root)
    out: list[tuple[int, GateFinding]] = []
    for node in ast.walk(tree):
        line = getattr(node, "lineno", 0)
        target = _sys_path_target(node)
        if target is not None:
            names = _str_constants(target)
            if names and names <= set(LOCAL_ROOTS):
                continue  # the stamped template's `sys.path.insert(0, REPO / "lib")`
            out.append(
                (
                    line,
                    coded(
                        WARNING,
                        f"{where}:{line}",
                        f"`sys.path` gains "
                        f"{', '.join(sorted(names)) or 'a computed path'} · imports "
                        f"after it may resolve outside lib/ and src/, which the "
                        f"stamp does not follow",
                        rule=LAB_019,
                        fix=fix,
                        evidence_kind=STATIC_EVIDENCE,
                    ),
                )
            )
        elif own and isinstance(node, ast.Call) and _call_name(node) in DYNAMIC_LOADERS:
            if _loads_area_file(node, area):
                continue  # the stamped analysis skeleton loading its own 01_measure.py
            out.append(
                (
                    node.lineno,
                    coded(
                        WARNING,
                        f"{where}:{node.lineno}",
                        f"`{_call_name(node)}(…)` loads code at run time · the "
                        f"stamp covers a loaded file only when a promise's scope "
                        f"declares it, and this check does not resolve the "
                        f"path, so it cannot tell whether one does",
                        rule=LAB_019,
                        fix=loaded_fix,
                        evidence_kind=STATIC_EVIDENCE,
                    ),
                )
            )
        elif own and isinstance(node, ast.Constant) and isinstance(node.value, str):
            foreign = sorted(
                {m for m in AREA_IN_PATH.findall(node.value) if m != area.name}
            )
            if foreign:
                out.append(
                    (
                        node.lineno,
                        coded(
                            WARNING,
                            f"{where}:{node.lineno}",
                            f"names area `{foreign[0]}` · the stamp follows no "
                            f"path into another area; a file there is covered "
                            f"only when a promise's scope declares it, which "
                            f"this check does not compare",
                            rule=LAB_019,
                            fix=loaded_fix,
                            evidence_kind=STATIC_EVIDENCE,
                        ),
                    )
                )
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            out += _import_findings(node, area, repo, where, import_fix)
    return out


def stamp_coverage_findings(area: Path, repo: Path) -> list[GateFinding]:
    """Code the stamp cannot follow (static evidence, WARNING only): a
    `sys.path` edit that does not point at `lib/` or `src/`, a dynamic
    loader, a path naming another area, an import resolving outside
    `lib/` and `src/`. The stamp (`scope_sha.area_stamp`) walks static
    imports into LOCAL_ROOTS and the files a promise's scope declares, so it
    sees a change to what these lines pull in only where a scope declares
    it. Each finding is the line's form (a call by that name, a string
    naming an area): whether the line runs, whether a scope declares what
    it pulls in, and whether that reaches the number, is not checked."""
    out: list[tuple[str, int, GateFinding]] = []
    try:
        helpers = imported_repo_helpers(area, repo)
    except SourceError as exc:
        return [unreadable_source(exc)]
    for path in area_files(area):
        out += [(str(path), n, f) for n, f in _coverage_in(path, area, repo, own=True)]
    for path in helpers:
        out += [(str(path), n, f) for n, f in _coverage_in(path, area, repo, own=False)]
    # ast.walk is breadth-first; the reader wants source order (the line on
    # a tie)
    return [f for _, _, f in sorted(out, key=lambda t: (t[0], t[1], t[2].line))]
