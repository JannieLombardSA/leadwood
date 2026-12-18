"""Check the code against the project's coding standard.

Run before every release (the release workflow and the tests run it):

    python3 tools/check_standard.py

Rules checked (see docs/STANDARD.md):
  1. PEP 8 layout, lines of at most 79 characters (pycodestyle).
  2. A docstring for every module, class and function (PEP 257).
  3. At most 3 parameters per function (more go in one object).
  4. No conditional expression inside another.
  5. No control blocks nested deeper than 3.
  6. No parameter given a new value inside its function.
  7. No colour values in Python code (they live in tokens.json).
  8. No sentences in the ViewModels and Views (they live in the
     words file), and every words key used exists and is used.
"""

import ast
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PACKAGE = ROOT / "gpu_dashboard"
WORDS_FILE = PACKAGE / "resources" / "lang" / "en-GB.json"
MAX_LINE = 79
MAX_PARAMS = 3
MAX_DEPTH = 3
BLOCKS = (ast.If, ast.For, ast.While, ast.With, ast.Try)
FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)
TEXT_LAYERS = ("viewmodels", "views")
# Keys built at run time from a prefix and a value.
DYNAMIC_PREFIXES = ("glyph.", "vendor.", "secure_boot.")
COLOUR = re.compile(r"#[0-9a-fA-F]{6}\b|\brgba?\(")
WORDS_KEY = re.compile(r"^[a-z_]+(\.[a-z0-9_]+)+$")
FILE_ENDINGS = (".qss", ".json", ".svg", ".log", ".py", ".md")
SENTENCE = re.compile(r"[A-Za-z]{2,}\s+[A-Za-z]{2,}")


def python_files():
    """Return every Python file of the app, its tools and tests."""
    folders = (PACKAGE, ROOT / "tools", ROOT / "tests")
    return sorted(p for folder in folders for p in folder.rglob("*.py"))


def check_layout(files):
    """Return PEP 8 problems found by pycodestyle."""
    try:
        result = subprocess.run(
            [sys.executable, "-m", "pycodestyle",
             f"--max-line-length={MAX_LINE}", *map(str, files)],
            capture_output=True, text=True, check=False)
    except OSError as error:
        return [f"pycodestyle could not run: {error}"]
    if "No module named pycodestyle" in result.stderr:
        return ["pycodestyle is not installed (pip install pycodestyle)"]
    return result.stdout.splitlines()


def _params(node):
    """Return the parameter names of a function, without self and cls."""
    args = node.args
    names = [a.arg for a in args.posonlyargs + args.args + args.kwonlyargs]
    return [n for n in names if n not in ("self", "cls")]


def _depth(node, level=0):
    """Return the deepest nesting of control blocks under `node`."""
    deepest = level
    for child in ast.iter_child_nodes(node):
        if isinstance(child, FUNCTIONS + (ast.ClassDef, ast.Lambda)):
            continue
        step = 1 if isinstance(child, BLOCKS) else 0
        deepest = max(deepest, _depth(child, level + step))
    return deepest


def _reassigned(node, params):
    """Return the parameters given a new value inside a function."""
    found = set()
    for child in ast.walk(node):
        targets = []
        if isinstance(child, ast.Assign):
            targets = child.targets
        elif isinstance(child, (ast.AugAssign, ast.AnnAssign)):
            targets = [child.target]
        found.update(t.id for t in targets
                     if isinstance(t, ast.Name) and t.id in params)
    return found


def check_structure(path, tree):
    """Return docstring, parameter, nesting and conditional problems."""
    where = path.relative_to(ROOT)
    problems = []
    if ast.get_docstring(tree) is None:
        problems.append(f"{where}: module has no docstring")
    for node in ast.walk(tree):
        if isinstance(node, FUNCTIONS + (ast.ClassDef,)):
            if ast.get_docstring(node) is None:
                problems.append(f"{where}:{node.lineno}: {node.name} "
                                "has no docstring")
        if isinstance(node, FUNCTIONS):
            problems += _function_problems(where, node)
        if isinstance(node, ast.IfExp) and any(
                isinstance(n, ast.IfExp) for n in ast.walk(node.body)
                ) or isinstance(node, ast.IfExp) and isinstance(
                node.orelse, ast.IfExp):
            problems.append(f"{where}:{node.lineno}: conditional "
                            "expression inside another")
    return problems


def _function_problems(where, node):
    """Return the parameter and nesting problems of one function."""
    problems = []
    params = _params(node)
    if len(params) > MAX_PARAMS:
        problems.append(f"{where}:{node.lineno}: {node.name} has "
                        f"{len(params)} parameters (at most {MAX_PARAMS})")
    if _depth(node) > MAX_DEPTH:
        problems.append(f"{where}:{node.lineno}: {node.name} nests "
                        f"deeper than {MAX_DEPTH}")
    for name in sorted(_reassigned(node, set(params))):
        problems.append(f"{where}:{node.lineno}: {node.name} gives "
                        f"parameter '{name}' a new value")
    return problems


def _docstrings(tree):
    """Return the ids of every docstring constant in `tree`."""
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, FUNCTIONS + (ast.ClassDef, ast.Module)):
            body = node.body
            if body and isinstance(body[0], ast.Expr) and isinstance(
                    body[0].value, ast.Constant):
                found.add(id(body[0].value))
    return found


def _logging_strings(tree):
    """Return the ids of string constants passed to LOG calls."""
    found = set()
    for node in ast.walk(tree):
        if (isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and isinstance(node.func.value, ast.Name)
                and node.func.value.id == "LOG"):
            found.update(id(a) for a in node.args
                         if isinstance(a, ast.Constant))
    return found


def check_text(path, tree):
    """Return colour values in code, and sentences in the UI layers."""
    where = path.relative_to(ROOT)
    skip = _docstrings(tree) | _logging_strings(tree)
    in_ui = path.parent.name in TEXT_LAYERS
    problems = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Constant) or id(node) in skip:
            continue
        if not isinstance(node.value, str):
            continue
        if COLOUR.search(node.value):
            problems.append(f"{where}:{node.lineno}: colour value in "
                            "code (use tokens.json)")
        if in_ui and SENTENCE.search(node.value):
            problems.append(f"{where}:{node.lineno}: words in code "
                            f"(use the words file): {node.value[:40]!r}")
    return problems


def check_words(trees):
    """Return words keys used but missing, and keys never used."""
    words = json.loads(WORDS_FILE.read_text(encoding="utf-8"))
    sections = {key.split(".")[0] for key in words}
    used = set()
    for tree in trees:
        for node in ast.walk(tree):
            if (isinstance(node, ast.Constant)
                    and isinstance(node.value, str)
                    and WORDS_KEY.match(node.value)
                    and not node.value.endswith(FILE_ENDINGS)
                    and node.value.split(".")[0] in sections):
                used.add(node.value)
    problems = [f"words key used but missing: {key}"
                for key in sorted(used - set(words))]
    problems += [f"words key never used: {key}"
                 for key in sorted(set(words) - used)
                 if not key.startswith(DYNAMIC_PREFIXES)]
    return problems


def run_checks():
    """Return every problem found; an empty list means all is well."""
    files = python_files()
    problems = check_layout(files)
    package_trees = []
    for path in files:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        problems += check_structure(path, tree)
        if PACKAGE in path.parents:
            problems += check_text(path, tree)
            package_trees.append(tree)
    problems += check_words(package_trees)
    return problems


def main():
    """Print the problems and return 1 if there are any."""
    problems = run_checks()
    for problem in problems:
        print(problem)
    print(f"{len(problems)} problem(s) found.")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
