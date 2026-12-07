"""The fence of spec IB1 section 7: the image bias is analysis data.

No scoring, fit, pool, or commonness code reads the image bias modules
or their output directory. The scan reads each Python module of the
code directories. It finds an import of the two modules, and it finds
the name of the output directory in the text of a module. A new reader
of the table is thus a diff of ALLOWED here, and a question for the
owner (rule I6).
"""

import ast
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]

SCANNED_DIRECTORIES = ("core", "pipeline", "pool", "providers", "service",
                       "tools", "validation")

MODULES = ("service.image_bias", "service.image_bias_stat")

# The modules that can import an image bias module.
IMPORT_ALLOWED = {
    # The shell reads the pure statistic.
    "service/image_bias.py",
    # The operator command gives its arguments to the shell (spec OC1
    # section 3.4, decision D8 of spec IB1).
    "service/operator_cli.py",
    # The instant audit uses the wiring with no network of spec IB1
    # section 5 (cache_only_providers) and the names of the provider
    # keys. It does not read the table or its directory (spec IA1
    # section 11, open ruling O4).
    "service/instant_audit.py",
}

# The modules that can hold the name of the command or of its output
# directory. The transport names the spec in its docstring, and the
# plan table names the operator command.
NAME_ALLOWED = IMPORT_ALLOWED | {
    "service/image_bias_stat.py",
    "service/operator_plan.py",
    "providers/cache_only.py",
}

NAMES = ("image-bias", "image_bias")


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
    # The scan is not empty, and it reads the modules that must not
    # read the table.
    for name in ("core/ranking.py", "core/normalize.py", "core/fusion.py",
                 "pipeline/score.py", "pipeline/commonness.py",
                 "validation/fit.py", "service/scoring.py",
                 "service/public.py", "service/index.py"):
        assert name in names
    assert IMPORT_ALLOWED <= names and NAME_ALLOWED <= names


def test_no_other_module_imports_the_image_bias_modules() -> None:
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


def test_no_other_module_names_the_command_or_its_directory() -> None:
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
    imported = _imports(REPO / "service" / "image_bias_stat.py")
    assert {name.split(".")[0] for name in imported} \
        <= {"collections", "numpy"}
