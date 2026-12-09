"""Module boundary enforcement. Walks the import graph of the backend and fails the build if:

- a module app imports another module app (only `<other>.services` is allowed);
- a module app references another module's models by string (FK "other.Model",
  apps.get_model, import_module), which is the usual way around an import rule;
- core or coordination import any module app (they must stay below the modules).

tests/ is exempt: cross-cutting tests may import anything.
"""

import ast
import re
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parent.parent
MODULES = {"kisanmandi", "khetisadhan", "fasalmitra", "avsheshsetu", "yojanamitra"}
PLATFORM = {"core", "coordination"}
ALLOWED_CROSS_MODULE_SUBMODULES = {"services"}
_STRING_REF = re.compile(r"^(?P<app>[a-z_]+)\.(?P<rest>[A-Za-z_][\w.]*)$")
_DYNAMIC_CALLS = {"get_model", "import_module", "__import__"}


def find_violations(source: str, owner: str, filename: str = "<source>") -> list[str]:
    forbidden = MODULES - {owner} if owner in MODULES else set(MODULES)
    tree = ast.parse(source, filename=filename)
    problems: list[str] = []

    def check_dotted(dotted: str, lineno: int, via: str) -> None:
        parts = dotted.split(".")
        top = parts[0]
        if top not in forbidden:
            return
        if owner in MODULES and len(parts) > 1 and parts[1] in ALLOWED_CROSS_MODULE_SUBMODULES:
            return
        problems.append(f"{filename}:{lineno}: {owner} must not use {dotted} ({via})")

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                check_dotted(alias.name, node.lineno, "import")
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            top = node.module.split(".")[0]
            if top in forbidden:
                if "." in node.module:
                    check_dotted(node.module, node.lineno, "from-import")
                else:  # `from other import models, services`
                    for alias in node.names:
                        check_dotted(f"{node.module}.{alias.name}", node.lineno, "from-import")
        elif isinstance(node, ast.Call):
            fn = node.func
            name = fn.attr if isinstance(fn, ast.Attribute) else getattr(fn, "id", "")
            if name in _DYNAMIC_CALLS and node.args:
                arg = node.args[0]
                if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                    check_dotted(arg.value, node.lineno, f"{name}()")
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            m = _STRING_REF.match(node.value)
            # "other.Model" lazy references; skip lower-case dotted strings like settings paths
            if m and m["app"] in forbidden and m["rest"][0].isupper():
                problems.append(
                    f"{filename}:{node.lineno}: {owner} references {node.value} by string"
                )
    return problems


def _owner_of(path: Path) -> str | None:
    rel = path.relative_to(BACKEND)
    top = rel.parts[0]
    return top if top in MODULES | PLATFORM else None


def _python_files():
    for p in BACKEND.rglob("*.py"):
        if ".venv" in p.parts or "node_modules" in p.parts:
            continue
        if _owner_of(p) is not None:
            yield p


def test_walk_finds_the_apps():
    owners = {_owner_of(p) for p in _python_files()}
    assert owners == MODULES | PLATFORM, "boundary walk is not seeing every app"


def test_no_boundary_violations_in_repo():
    problems: list[str] = []
    for p in _python_files():
        owner = _owner_of(p)
        problems += find_violations(
            p.read_text(encoding="utf-8"), owner, str(p.relative_to(BACKEND))
        )
    assert not problems, "\n".join(problems)


# --- the checker itself must detect violations, or the test above proves nothing -------------


@pytest.mark.parametrize(
    "source",
    [
        "from kisanmandi.models import Listing",
        "import kisanmandi.models",
        "from kisanmandi import models",
        "from khetisadhan.models import Resource as R",
        "x = models.ForeignKey('kisanmandi.Listing', on_delete=models.CASCADE)",
        "from django.apps import apps\nL = apps.get_model('kisanmandi.Listing')",
        "import importlib\nimportlib.import_module('kisanmandi.models')",
    ],
)
def test_checker_detects_cross_module_violations(source):
    assert find_violations(source, "fasalmitra"), source


@pytest.mark.parametrize(
    "source",
    [
        "from kisanmandi.services import get_order",
        "from kisanmandi import services",
        "from core.models import BaseModel",
        "from coordination import registry",
        "from fasalmitra.models import Harvest",  # own app
        "x = 'kisanmandi.models'  # lower-case dotted path, not a model reference",
    ],
)
def test_checker_allows_legitimate_imports(source):
    assert find_violations(source, "fasalmitra") == [], source


@pytest.mark.parametrize("owner", ["core", "coordination"])
def test_platform_apps_may_not_import_modules(owner):
    assert find_violations("from kisanmandi.services import x", owner)
    assert find_violations("from kisanmandi.models import x", owner)
