"""Check the code against the project's coding standard.

Run before every release (the release workflow and the tests run it):

    python3 tools/check_standard.py

Rules checked (see docs/STANDARD.md):
  1. PEP 8 layout, lines of at most 79 characters (pycodestyle).
  2. A docstring for every module, class and function (PEP 257),
     and for every function an "Arguments:" section naming each
     parameter ("name -- what it is") and a "Returns:" section when it
     gives back a value, as the coding guide's PEP 257 example shows.
  2a. A comment saying what each regular expression matches.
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

# The project folder (this file is in tools/).
ROOT = Path(__file__).resolve().parent.parent
PACKAGE = ROOT / "gpu_dashboard"
WORDS_FILE = PACKAGE / "resources" / "lang" / "en-GB.json"
AREAS_FILE = PACKAGE / "resources" / "report" / "areas.json"
# The coding guides' limits.
MAX_LINE = 79
MAX_PARAMS = 3
MAX_DEPTH = 3
# Statements that open a nested block, for the nesting limit.
BLOCKS = (ast.If, ast.For, ast.While, ast.With, ast.Try)
FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)
# Folders where a sentence in the code is an error (it belongs in the
# words file). Models may hold technical text such as command names.
TEXT_LAYERS = ("viewmodels", "views")
# Keys built at run time from a prefix and a value.
DYNAMIC_PREFIXES = ("glyph.", "vendor.", "secure_boot.")
# "#00b894" or "rgba(" in code: a colour outside the style file.
COLOUR = re.compile(r"#[0-9a-fA-F]{6}\b|\brgba?\(")
# Something shaped like a words key: "tile.temp.title"
WORDS_KEY = re.compile(r"^[a-z_]+(\.[a-z0-9_]+)+$")
# Text like "app.qss" looks like a words key but is a file name.
FILE_ENDINGS = (".qss", ".json", ".svg", ".log", ".py", ".md")
# Two words of two or more letters with space between: a sentence.
SENTENCE = re.compile(r"[A-Za-z]{2,}\s+[A-Za-z]{2,}")
# A call that uses a regular expression: re.compile(, re.search( ...
REGEX_CALL = re.compile(r"\bre\.(?:compile|search|match|fullmatch|sub|"
                        r"findall|finditer|split)\(")


def python_files():
    """List every Python file of the app, its tools and its tests.

    Returns:
    The paths, sorted.
    """
    folders = (PACKAGE, ROOT / "tools", ROOT / "tests")
    return sorted(p for folder in folders for p in folder.rglob("*.py"))


def check_layout(files):
    """Check the layout rules (PEP 8) with pycodestyle.

    Arguments:
    files -- the files to check

    Returns:
    One message per problem.
    """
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
    """List a function's parameters, not counting self and cls.

    Arguments:
    node -- the function's syntax tree

    Returns:
    The parameter names.
    """
    args = node.args
    names = [a.arg for a in args.posonlyargs + args.args + args.kwonlyargs]
    return [n for n in names if n not in ("self", "cls")]


def _depth(node, level=0):
    """Measure how deeply blocks are nested inside a function.

    Functions, classes and lambdas inside it are measured on their own.

    Arguments:
    node -- the syntax tree to measure
    level -- the depth reached so far (for the recursion)

    Returns:
    The deepest nesting found.
    """
    deepest = level
    for child in ast.iter_child_nodes(node):
        if isinstance(child, FUNCTIONS + (ast.ClassDef, ast.Lambda)):
            continue
        step = 1 if isinstance(child, BLOCKS) else 0
        deepest = max(deepest, _depth(child, level + step))
    return deepest


def _reassigned(node, params):
    """Find parameters that are given a new value inside a function.

    Arguments:
    node -- the function's syntax tree
    params -- its parameter names

    Returns:
    The names reassigned.
    """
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
    """Check a file's descriptions and how its functions are built.

    Arguments:
    path -- the file
    tree -- its syntax tree

    Returns:
    One message per problem.
    """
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


def _returns_value(node):
    """Return True when a function gives back a value.

    Arguments:
    node -- the function's syntax tree

    Returns:
    True if any return statement in the function itself (not in a
    function defined inside it) returns something other than None.
    """
    stack = list(node.body)
    while stack:
        child = stack.pop()
        if isinstance(child, FUNCTIONS + (ast.ClassDef, ast.Lambda)):
            continue
        if isinstance(child, ast.Return) and child.value is not None and \
                not (isinstance(child.value, ast.Constant)
                     and child.value.value is None):
            return True
        stack.extend(ast.iter_child_nodes(child))
    return False


def _docstring_problems(where, node):
    """Return the missing parts of one function's docstring.

    Arguments:
    where -- the file's path, for the messages
    node -- the function's syntax tree

    Returns:
    A list of problem messages; empty when the docstring is complete.
    """
    text = ast.get_docstring(node) or ""
    problems = []
    params = _params(node)
    if params and "Arguments:" not in text:
        problems.append(f"{where}:{node.lineno}: {node.name} docstring "
                        "has no Arguments: section")
    for name in params:
        # A line starting with the name and " --", e.g.
        # "    timeout -- seconds to wait"; "**values --" also counts.
        if params and "Arguments:" in text and \
                not re.search(rf"^\s*\*{{0,2}}{name} --", text, re.M):
            problems.append(f"{where}:{node.lineno}: {node.name} docstring "
                            f"does not describe argument '{name}'")
    if _returns_value(node) and "Returns:" not in text:
        problems.append(f"{where}:{node.lineno}: {node.name} docstring "
                        "has no Returns: section")
    return problems


def check_regex_comments(path):
    """Return each regular expression that has no comment beside it.

    Arguments:
    path -- the Python file to check

    Returns:
    A list of problem messages, one per uncommented regular expression.
    """
    where = path.relative_to(ROOT)
    lines = path.read_text(encoding="utf-8").splitlines()
    problems = []
    for number, line in enumerate(lines):
        if not REGEX_CALL.search(line) or line.lstrip().startswith("#"):
            continue
        # The comment may sit on the line itself or on one of the few
        # lines above it, when the expression is inside a longer
        # statement.
        above = [lines[n].strip() for n in range(max(0, number - 3), number)]
        if "#" not in line and not any(a.startswith("#") for a in above):
            problems.append(f"{where}:{number + 1}: regular expression "
                            "without a comment saying what it matches")
    return problems


def _function_problems(where, node):
    """Check one function's description, parameters and nesting.

    Arguments:
    where -- the file's path, for the messages
    node -- the function's syntax tree

    Returns:
    One message per problem.
    """
    problems = _docstring_problems(where, node)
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
    """Find every description (docstring) in a file.

    Arguments:
    tree -- the file's syntax tree

    Returns:
    The ids of their text constants, so check_text() can skip them.
    """
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, FUNCTIONS + (ast.ClassDef, ast.Module)):
            body = node.body
            if body and isinstance(body[0], ast.Expr) and isinstance(
                    body[0].value, ast.Constant):
                found.add(id(body[0].value))
    return found


def _logging_strings(tree):
    """Find the texts written to the log (they are for developers and
    stay in English in the code, not the words file).

    Arguments:
    tree -- the file's syntax tree

    Returns:
    The ids of those text constants.
    """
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
    """Find colours in code, and sentences in the ViewModels and Views.

    Arguments:
    path -- the file
    tree -- its syntax tree

    Returns:
    One message per problem.
    """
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
    """Check the words file against the code.

    Arguments:
    trees -- the syntax trees of every file in the package

    Returns:
    One message per key used but missing from the words file, and per
    key in the file that nothing uses (keys built at run time, such
    as "glyph." + level, are allowed).
    """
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
    used |= _area_keys()
    problems = [f"words key used but missing: {key}"
                for key in sorted(used - set(words))]
    problems += [f"words key never used: {key}"
                 for key in sorted(set(words) - used)
                 if not key.startswith(DYNAMIC_PREFIXES)]
    return problems


def _area_keys():
    """Read the area keys from the report areas file.

    They are words keys too, but they live in a data file rather than
    in the code, so the words check would not see them otherwise.

    Returns:
    The set of area keys the file uses.
    """
    data = json.loads(AREAS_FILE.read_text(encoding="utf-8"))
    keys = set(data["areas"]) | {data["fallback"]}
    return keys | {area for _, area in data["modules"]}


def run_checks():
    """Run every check.

    Returns:
    Every problem found; an empty list means all is well.
    """
    files = python_files()
    problems = check_layout(files)
    package_trees = []
    for path in files:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        problems += check_structure(path, tree)
        problems += check_regex_comments(path)
        if PACKAGE in path.parents:
            problems += check_text(path, tree)
            package_trees.append(tree)
    problems += check_words(package_trees)
    return problems


def main():
    """Print the problems.

    Returns:
    1 if there are any (which fails the release workflow), else 0.
    """
    problems = run_checks()
    for problem in problems:
        print(problem)
    print(f"{len(problems)} problem(s) found.")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
