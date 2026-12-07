"""The fence of spec IA1 section 6: the instant audit is analysis data.

No scoring, fit, pool, or commonness code reads the two modules of the
instant audit. The scan reads each Python module of the code
directories. It finds an import of the two modules, and it finds the
name of the command in the text of a module. A new reader of the audit
is thus a diff of ALLOWED here, and a question for the owner (rule I6).
"""

import ast
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]

SCANNED_DIRECTORIES = ("core", "pipeline", "pool", "providers", "service",
                       "tools", "validation")

MODULES = ("service.instant_audit", "service.instant_audit_stat")

# The modules that can import a module of the instant audit.
IMPORT_ALLOWED = {
    # The shell reads the pure statistic.
    "service/instant_audit.py",
    # The operator command gives its arguments to the shell (spec OC1
    # section 3.4, decision D7 of spec IA1).
    "service/operator_cli.py",
}

# The modules that can hold the name of the command: the two modules,
# the operator command, and its plan table.
NAME_ALLOWED = IMPORT_ALLOWED | {
    "service/instant_audit_stat.py",
    "service/operator_plan.py",
}

NAMES = ("instant-audit", "instant_audit")

# The fit side of tests/unit/test_fit_isolation.py: a module that reads
# the trials of the players imports not one of these (rule I6).
FIT_SIDE = ("validation.fit", "validation.v1", "validation.v2",
            "validation.v3", "validation.v4", "validation.v5",
            "validation.v6", "validation.fitconfig", "validation.generator",
            "validation.generalize", "validation.splits")


def _modules() -> list[Path]:
    return sorted(path for directory in SCANNED_DIRECTORIES
                  for path in (REPO / directory).rglob("*.py"))


def _imports(path: Path) -> set[str]:
    """Each imported name in full: `from a import b` reads as a.b."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
            names.update(f"{node.module}.{alias.name}"
                         for alias in node.names)
    return names


def test_the_scan_reads_the_code_directories() -> None:
    names = {path.relative_to(REPO).as_posix() for path in _modules()}
    for name in ("core/ranking.py", "core/normalize.py", "core/fusion.py",
                 "pipeline/score.py", "pipeline/commonness.py",
                 "validation/fit.py", "service/scoring.py",
                 "service/public.py", "service/settle.py",
                 "service/server.py"):
        assert name in names
    assert IMPORT_ALLOWED <= names and NAME_ALLOWED <= names


def test_no_other_module_imports_the_instant_audit_modules() -> None:
    found = []
    for path in _modules():
        name = path.relative_to(REPO).as_posix()
        if name in IMPORT_ALLOWED:
            continue
        for imported in _imports(path):
            if any(imported == module or imported.startswith(module + ".")
                   for module in MODULES):
                found.append((name, imported))
    assert found == []


def test_no_other_module_names_the_command() -> None:
    found = []
    for path in _modules():
        name = path.relative_to(REPO).as_posix()
        if name in NAME_ALLOWED:
            continue
        text = path.read_text(encoding="utf-8")
        if any(word in text for word in NAMES):
            found.append(name)
    assert found == []


def test_the_pure_statistic_reads_no_store_and_no_provider() -> None:
    imported = _imports(REPO / "service" / "instant_audit_stat.py")
    assert {name.split(".")[0] for name in imported} \
        <= {"collections", "math", "numpy", "typing"}


def test_the_two_modules_import_no_fit_side_module() -> None:
    for name in ("instant_audit.py", "instant_audit_stat.py"):
        imported = _imports(REPO / "service" / name)
        found = sorted(
            item for item in imported
            if any(item == module or item.startswith(module + ".")
                   for module in FIT_SIDE))
        assert found == []
