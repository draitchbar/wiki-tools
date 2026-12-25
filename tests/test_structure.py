"""The code's structure (docs/adr.md, 16, 29 and 30), read from the syntax tree
of every tracked .py under plugins/ and scripts/:

1. a module imports only its own layer of LAYERS or a lower one; a wrapper
   only wrapperlib and its own folder; scripts/ none of the plugin;
2. a pure module (the lowest layer, every *_model.py and *_view.py) does no
   I/O, and its own test file uses no files, processes or patches;
3. no function changes a list, dict or set bound at module level;
4. no function changes one of its parameters;
5. in a module that isn't on ruff.toml's UP031 lists, only `main`, `_main` and
   `op_*` write output;
6. every name in LAYERS, ALLOWED and those lists exists, an entry that is no
   longer needed fails, and docs/layout.md's diagram draws LAYERS.

Not seen: an alias of a parameter or of module state, a parameter after the
function rebinds it, `p += [...]`, a change made by a called function or to a
lambda's own parameter, I/O through an object passed in (allowed: the caller
chose it), an import by string, output through a helper imported from
elsewhere than sourcelib or wrapperlib. Cycles between commands aren't
checked."""

import ast
import re
import tomllib

import pytest

from conftest import TESTS
from test_code_size import modules
from test_docs import DIAGRAM, PART, PARTS

REPO = TESTS.parent
SCRIPTS = "plugins/wiki/scripts/"
SOURCES = "plugins/wiki/sources/"

# Lowest first.
LAYERS = {
    "pure": {"hookjson", "merge_rules", "ontology_rules", "query_view", "wikitext"},
    "contract": {"contract"},
    "guard, Copilot": {"guard_copilot"},
    "guard": {"guard"},
    "shared": {"pagelib", "sourcelib", "wiki_settings"},
    "readers": {"readers"},
    "reader checks": {"reader_checks"},
    "commands": {"cloud_update", "copilot_allows", "decode_download", "expand_saved", "file_snapshot",
                 "install_source", "lint", "ocr", "ontology", "ontology_check", "query", "save", "save_merge",
                 "session_start", "sources", "sync_status", "wiki_check", "wrapperlib"},
    "entry": {"wiki"},
}
PURE = LAYERS["pure"]
# The standard library a pure module may use: no I/O, no clock, no environment.
PURE_STDLIB = {"__future__", "collections", "dataclasses", "difflib", "enum", "functools", "heapq", "itertools",
               "json", "re", "types", "typing", "unicodedata"}
IMPURE_CALLS = {"print", "open", "input", "exec", "eval", "__import__"}
IMPURE_TEST_NAMES = {"tmp_path", "monkeypatch", "subprocess", "call_main"}
MUTATORS = {"add", "append", "appendleft", "clear", "difference_update", "discard", "extend", "extendleft",
            "insert", "intersection_update", "pop", "popitem", "popleft", "remove", "reverse", "setdefault", "sort",
            "symmetric_difference_update", "update"}
OUTPUT = {"out", "err", "note"}

# The exceptions to checks 3 to 5, "module.name": why. For check 3 the name
# is the state's, for 4 and 5 the function's.
_CACHE = "a cache: read once per process"
_GUARD = "the guard's code isn't rewritten for style (docs/adr.md, 16)"
_SAVE = "what save has done so far, for its report also after an error (#358)"
_FILLS = "fills a collection its caller hands in (#359)"
ALLOWED = {
    "contract._cache": _CACHE,
    "guard._DENY_PATTERNS": _CACHE,
    "sourcelib._pairs": _CACHE,
    "sourcelib._shown": "the paths native() converted, shown again as the user gave them",
    "sourcelib._sink": "err()'s redirect while quietly() runs, which puts it back",
    "wiki_settings._cloud": _CACHE,
    "guard.Sources.add_deny": _GUARD,
    "guard.Sources.add_settings": _GUARD,
    "guard._iter_words": _GUARD,
    "guard.decide": _GUARD,
    "save._later": _SAVE,
    "save._pushed": _SAVE,
    "decode_download._contents": _FILLS,
    "decode_download.saved_output": _FILLS,
    "gitcite._answers": _FILLS,
    "gitcite._clone": _FILLS,
    "gitrepo.pick_root": _FILLS,
    "sourcelib.needed_rules": _FILLS,
}

# The modules on ruff.toml's UP031 lists for good, and how many others are
# (older ones: the number only goes down).
UP031_KEPT = {"contract", "guard", "guard_copilot", "hookjson", "pii_check", "wiki"}
UP031_OLDER = 26


def stem(path):
    return path.rsplit("/", 1)[-1].removesuffix(".py")


def folder(path):
    return path.rpartition("/")[0]


def is_pure(path):
    return stem(path) in PURE or stem(path).endswith(("_model", "_view"))


def runtime_nodes(tree):
    """Every node but those under `if TYPE_CHECKING:`."""
    todo = [tree]
    while todo:
        node = todo.pop()
        yield node
        if isinstance(node, ast.If) and isinstance(node.test, ast.Name) and node.test.id == "TYPE_CHECKING":
            todo.extend(node.orelse)
        else:
            todo.extend(ast.iter_child_nodes(node))


def imports(tree):
    """The top names of the modules imported at run time, in functions too."""
    found = set()
    for n in runtime_nodes(tree):
        if isinstance(n, ast.Import):
            found |= {a.name.split(".")[0] for a in n.names}
        elif isinstance(n, ast.ImportFrom):
            found.add((n.module or "").split(".")[0])
    return found


def importable(path, paths):
    """The repo's modules this file may import, or None where no rule places it."""
    beside = {stem(p) for p in paths if folder(p) == folder(path)}
    if path.startswith(SOURCES):
        return beside | {"wrapperlib"}
    if path.startswith("scripts/"):
        return beside
    names = list(LAYERS.values())
    at = next((i for i, layer in enumerate(names) if path == SCRIPTS + stem(path) + ".py" and stem(path) in layer), None)
    return None if at is None else set().union(*names[:at + 1])


def layer_problems(path, text, paths):
    may = importable(path, paths)
    if may is None:
        return ["%s: in no layer of LAYERS" % path]
    return ["%s: imports %s, from a higher layer or another folder" % (path, name)
            for name in sorted(imports(ast.parse(text)) & {stem(p) for p in paths} - may)]


def purity_problems(path, text):
    """What a pure module may not do."""
    tree = ast.parse(text)
    bad = [] if stem(path) in PURE or not path.startswith(SCRIPTS) else [
        "%s: a *_model.py or *_view.py belongs in the pure layer" % path]
    bad += ["%s: imports %s, not pure" % (path, n) for n in sorted(imports(tree) - PURE_STDLIB)
            if not is_pure(n)]
    return bad + ["%s:%d: calls %s()" % (path, n.lineno, n.func.id) for n in ast.walk(tree)
                  if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in IMPURE_CALLS]


def unit_test_problems(path, text):
    """The files, processes and patches a pure module's own test file uses."""
    used = set()
    for n in ast.walk(ast.parse(text)):
        used |= {getattr(n, field, None) for field in ("id", "attr", "arg", "name", "value")
                 if isinstance(getattr(n, field, None), str)}
    return ["%s: uses %s: test it at the command's main" % (path, name) for name in sorted(used & IMPURE_TEST_NAMES)]


FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)


def functions(tree, prefix="", nested=True):
    """(qualified name, node) of every function, methods too."""
    for n in ast.iter_child_nodes(tree):
        named = isinstance(n, (*FUNCTIONS, ast.ClassDef))
        name = prefix + n.name if named else prefix
        if isinstance(n, FUNCTIONS):
            yield name, n
        if nested or not isinstance(n, FUNCTIONS):
            yield from functions(n, name + "." if named else prefix, nested)


def parameters(fn):
    a = fn.args
    return {p.arg for p in (*a.posonlyargs, *a.args, *a.kwonlyargs, a.vararg, a.kwarg) if p} - {"self", "cls"}


def bindings(fn):
    """{name: the first line that binds it} in the function itself."""
    found = {}
    todo = list(fn.body)
    while todo:
        n = todo.pop()
        if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store):
            found[n.id] = min(n.lineno, found.get(n.id, n.lineno))
        if not isinstance(n, (*FUNCTIONS, ast.ClassDef, ast.Lambda)):
            todo.extend(ast.iter_child_nodes(n))
    return found


def base_name(node):
    """x of x[...], x.y and x[...].y, else ""."""
    while isinstance(node, (ast.Subscript, ast.Attribute)):
        node = node.value
    return node.id if isinstance(node, ast.Name) else ""


def changed_names(node):
    """The names whose value this one node changes in place."""
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in MUTATORS:
        return [base_name(node.func.value)]
    if isinstance(node, (ast.Subscript, ast.Attribute)) and isinstance(node.ctx, (ast.Store, ast.Del)):
        return [base_name(node)]
    return []


def changes(fn, shadowed=frozenset()):
    """(line, name) of every change in fn to a name bound outside it or to
    its parameter, a nested function's own names left out."""
    todo = list(fn.body)
    while todo:
        n = todo.pop()
        yield from ((n.lineno, name) for name in changed_names(n) if name and name not in shadowed)
        if isinstance(n, FUNCTIONS):
            yield from changes(n, shadowed | parameters(n) | set(bindings(n)))
        else:
            todo.extend(ast.iter_child_nodes(n))


def parameter_changes(path, text):
    """{"module.function": what it changes}."""
    found = {}
    for name, fn in functions(ast.parse(text)):
        bound = bindings(fn)
        for line, changed in changes(fn):
            if changed in parameters(fn) and line <= bound.get(changed, line):
                found["%s.%s" % (stem(path), name)] = "%s:%d: %s() changes its parameter %s" % (path, line, name, changed)
    return found


def state_changes(path, text):
    """{"module.state": where a function changes it}."""
    tree = ast.parse(text)
    state = {t.id for n in tree.body if isinstance(n, (ast.Assign, ast.AnnAssign))
             for t in ast.walk(n) if isinstance(t, ast.Name) and isinstance(t.ctx, ast.Store)}
    return {"%s.%s" % (stem(path), changed): "%s:%d: %s() changes the module's %s" % (path, line, name, changed)
            for name, fn in functions(tree, nested=False)
            for line, changed in changes(fn, parameters(fn) | set(bindings(fn))) if changed in state}


def output_names(tree):
    """The names that write output here, and {module: the attributes that do}."""
    names, holders = {"print"}, {"sys": {"stdout", "stderr"}}
    of = {"sourcelib": OUTPUT, "wrapperlib": OUTPUT, "sys": holders["sys"]}
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            holders.update({a.asname or a.name: of[a.name] for a in n.names if a.name in of})
        elif isinstance(n, ast.ImportFrom):
            names |= {a.asname or a.name for a in n.names if a.name in of.get(n.module, ())}
    return names, holders


def output_places(path, text):
    """{"module.function": the output it writes, though it is no controller}."""
    tree = ast.parse(text)
    names, holders = output_names(tree)
    owner = {id(n): name for name, fn in functions(tree, nested=False) for n in ast.walk(fn)}
    found = {}
    for n in ast.walk(tree):
        writes = (isinstance(n, ast.Name) and n.id in names) or (
            isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.attr in holders.get(n.value.id, ()))
        name = owner.get(id(n), "<module>")
        if writes and name not in ("main", "_main") and not name.startswith("op_"):
            found["%s.%s" % (stem(path), name)] = "%s:%d: %s writes output: leave it to main or op_*" % (path, n.lineno, name)
    return found


def exception_problems(found, allowed):
    """The hits, {name: message}, not in allowed, and its entries without a hit."""
    return [m for name, m in sorted(found.items()) if name not in allowed] + [
        "ALLOWED: %s no longer needs its entry" % name for name in sorted(set(allowed) - set(found))]


def up031_files(config):
    """The files ruff.toml's per-file-ignores exempt from UP031."""
    for pattern, rules in config["lint"]["per-file-ignores"].items():
        if "UP031" in rules:
            head, _, rest = pattern.partition("{")
            middle, _, tail = rest.partition("}")
            yield from (head + name + tail for name in middle.split(","))


def list_problems(layers, up031, paths):
    names = [n for layer in layers.values() for n in layer]
    older = [f for f in up031 if stem(f) not in UP031_KEPT]
    bad = ["LAYERS: %s is in two layers" % n for n in sorted(set(names)) if names.count(n) > 1]
    bad += ["LAYERS: no file for %s" % n for n in sorted(names) if SCRIPTS + n + ".py" not in paths]
    bad += ["ruff.toml, UP031: no file %s" % f for f in up031 if f not in paths]
    if len(older) != UP031_OLDER:
        bad.append("ruff.toml, UP031: %d older modules, not %d: a new module takes f-strings; "
                   "when one leaves the list, lower UP031_OLDER" % (len(older), UP031_OLDER))
    return bad


def diagram_problems(layers, diagram):
    """The layers diagram has one node per layer, `["name: module.py, ..."]`, highest first."""
    nodes = re.findall(r'\["([^":]+): ([^"]+)"\]', diagram)
    if [name for name, _ in nodes] != list(reversed(layers)):
        return ["the layers diagram draws %s, not %s" % ([name for name, _ in nodes], list(reversed(layers)))]
    return ["the layers diagram puts %s in %s" % (m, name) for name, text in nodes
            for m in re.findall(r"(\w+)\.py", text) if m not in layers[name]]


@pytest.fixture(scope="module")
def code():
    """{path: text} of the modules checked."""
    return {p: (REPO / p).read_text(encoding="utf-8") for p in modules()}


@pytest.fixture(scope="module")
def up031():
    return list(up031_files(tomllib.loads((REPO / "ruff.toml").read_text(encoding="utf-8"))))


@pytest.mark.checks("structure/files-found")
def test_scan_finds_the_modules(code):
    assert {SCRIPTS + "wiki.py", SOURCES + "codebase/git.py", "scripts/pii_check.py"} <= set(code)


@pytest.mark.checks("structure/layers")
def test_modules_import_downwards(code):
    bad = [p for path, text in code.items() for p in layer_problems(path, text, code)]
    assert not bad, "\n".join(bad)


@pytest.mark.checks("structure/pure-modules")
def test_pure_modules_are_pure(code):
    bad = [p for path, text in code.items() if is_pure(path) for p in purity_problems(path, text)]
    assert not bad, "\n".join(bad)


@pytest.mark.checks("structure/pure-tests")
def test_pure_modules_have_unit_tests(code):
    files = [TESTS / ("test_%s.py" % stem(path)) for path in code if is_pure(path)]
    assert TESTS / "test_wikitext.py" in files
    bad = [p for f in files if f.is_file() for p in unit_test_problems(f.name, f.read_text(encoding="utf-8"))]
    assert not bad, "\n".join(bad)


@pytest.mark.checks("structure/state-parameters-output")
def test_only_the_allowed_exceptions(code, up031):
    found = {}
    for path, text in code.items():
        found |= state_changes(path, text) | parameter_changes(path, text)
        if path not in up031:
            found |= output_places(path, text)
    bad = exception_problems(found, ALLOWED)
    assert not bad, "\n".join(bad)


@pytest.mark.checks("structure/lists-true")
def test_lists_are_true(code, up031):
    bad = list_problems(LAYERS, up031, code)
    assert not bad, "\n".join(bad)


@pytest.mark.checks("structure/layers-diagram")
def test_layers_diagram():
    page = (REPO / PARTS["layers"]).read_text(encoding="utf-8")
    drawn = [d for d in DIAGRAM.findall(page) if "layers" in PART.findall(d)]
    assert [diagram_problems(LAYERS, d) for d in drawn] == [[]]


# Each check on made-up text: hits and near misses.
READ, FAR = SOURCES + "a/read.py", SOURCES + "b/far.py"
CORE, LINT, PII = SCRIPTS + "sourcelib.py", SCRIPTS + "lint.py", "scripts/pii_check.py"
NEW = SCRIPTS + "new.py"
PATHS = [READ, SOURCES + "a/near.py", FAR, CORE, LINT, PII, NEW, SCRIPTS + "contract.py", SCRIPTS + "wrapperlib.py"]


@pytest.mark.parametrize("path, text, flagged", [
    pytest.param(LINT, "import sourcelib, os\nfrom contract import x", False, id="structure/import-lower"),
    pytest.param(CORE, "import lint", True, id="structure/import-higher"),
    pytest.param(CORE, "def f():\n    from lint import x", True, id="structure/import-in-function"),
    pytest.param(CORE, "if TYPE_CHECKING:\n    import lint", False, id="structure/import-types-only"),
    pytest.param(CORE, "if TYPE_CHECKING:\n    pass\nelse:\n    import lint", True, id="structure/import-types-else"),
    pytest.param(LINT, "import far", True, id="structure/import-wrapper"),
    pytest.param(NEW, "", True, id="structure/module-in-no-layer"),
    pytest.param(READ, "import wrapperlib, near", False, id="structure/wrapper-own-folder"),
    pytest.param(READ, "import far", True, id="structure/wrapper-other-folder"),
    pytest.param(READ, "import sourcelib", True, id="structure/wrapper-core"),
    pytest.param(PII, "import os", False, id="structure/repo-script"),
    pytest.param(PII, "import contract", True, id="structure/repo-script-plugin"),
])
def test_layer_problems(path, text, flagged):
    assert bool(layer_problems(path, text, PATHS)) == flagged


@pytest.mark.parametrize("name, text, flagged", [
    ("wikitext", "import re\nfrom hookjson import lower\nfrom collections.abc import Set", False),
    ("wikitext", "import os", True),
    ("wikitext", "import datetime", True),
    ("wikitext", "import contract", True),
    ("wikitext", "if TYPE_CHECKING:\n    import query", False),
    ("wikitext", "def f():\n    print(1)", True),
    ("wikitext", "def f(p):\n    p.open()", False),
    ("new_model", "", True),
    ("new_view", "", True),
], ids=["structure/pure-imports", "structure/pure-io", "structure/pure-clock", "structure/pure-imports-impure",
        "structure/pure-types-only", "structure/pure-print", "structure/pure-method-named-open",
        "structure/model-not-in-layer", "structure/view-not-in-layer"])
def test_purity_problems(name, text, flagged):
    assert is_pure(SCRIPTS + name + ".py")
    assert bool(purity_problems(SCRIPTS + name + ".py", text)) == flagged


@pytest.mark.parametrize("text, flagged", [
    ("def test_a(tmp_path):\n    pass", True),
    ("import subprocess", True),
    ("from conftest import call_main", True),
    ("import conftest\nconftest.call_main(f, [])", True),
    ("@pytest.mark.usefixtures('monkeypatch')\ndef test_a():\n    pass", True),
    ("def test_a():\n    'No tmp_path here.'\n    assert f('subprocesses') == 1", False),
], ids=["structure/unit-fixture", "structure/unit-import", "structure/unit-import-from", "structure/unit-attribute",
        "structure/unit-usefixtures", "structure/unit-near-miss"])
def test_unit_test_problems(text, flagged):
    assert bool(unit_test_problems("test_m.py", text)) == flagged


@pytest.mark.parametrize("text, names", [
    ("S = {}\ndef f():\n    S[1] = 2", {"m.S"}),
    ("S: list = []\nclass C:\n    def f(self):\n        S.append(1)", {"m.S"}),
    ("S = set()\ndef f():\n    def g():\n        S.add(1)", {"m.S"}),
    ("S = {}\nS[1] = 2\ndef f():\n    return S.get(1), S[1]", set()),
    ("S = {}\ndef f():\n    S = {}\n    S[1] = 2", set()),
    ("S = {}\ndef f(S):\n    def g():\n        S.clear()", set()),
], ids=["structure/state-item", "structure/state-method", "structure/state-nested", "structure/state-read",
        "structure/state-local", "structure/state-parameter"])
def test_state_changes(text, names):
    assert set(state_changes("a/m.py", text)) == names


@pytest.mark.parametrize("text, names", [
    ("def f(p):\n    p.append(1)", {"m.f"}),
    ("def f(*, p):\n    del p[0]", {"m.f"}),
    ("def f(p):\n    p.x.y = 1", {"m.f"}),
    ("def f(p):\n    def g():\n        p.add(1)", {"m.f"}),
    ("class C:\n    def f(self, p):\n        p[0] += 1", {"m.C.f"}),
    ("def f(p):\n    q = []\n    q.append(p)\n    return sorted(p), p.index(1), p[0]", set()),
    ("def f(p):\n    p = list(p)\n    p.append(1)", set()),
    ("def f(p):\n    def g():\n        p = []\n        p.append(1)", set()),
    ("class C:\n    def f(self):\n        self.x.append(1)", set()),
], ids=["structure/parameter-method", "structure/parameter-item", "structure/parameter-attribute",
        "structure/parameter-in-nested", "structure/parameter-of-method", "structure/parameter-read",
        "structure/parameter-copied", "structure/parameter-shadowed", "structure/parameter-self"])
def test_parameter_changes(text, names):
    assert set(parameter_changes("a/m.py", text)) == names


@pytest.mark.parametrize("text, names", [
    ("def f():\n    print(1)", {"m.f"}),
    ("import sourcelib as s\ndef f():\n    s.err('')", {"m.f"}),
    ("from wrapperlib import note as n\ndef f():\n    n('')", {"m.f"}),
    ("import sys\nclass C:\n    def main(self):\n        sys.stdout.write('')", {"m.C.main"}),
    ("print(1)", {"m.<module>"}),
    ("import sourcelib\ndef main():\n    sourcelib.out('')\ndef op_a():\n    def g():\n        print(1)", set()),
    ("import sys, sourcelib\ndef f(out, err):\n    out.append(err)\n    sourcelib.git(sys.argv)", set()),
], ids=["structure/output-print", "structure/output-err", "structure/output-note", "structure/output-stdout",
        "structure/output-top-level", "structure/output-controllers", "structure/output-near-miss"])
def test_output_places(text, names):
    assert set(output_places("a/m.py", text)) == names


@pytest.mark.parametrize("found, allowed, flagged", [
    ({"m.f": "x"}, {"m.f": "why"}, False),
    ({"m.f": "x"}, {}, True),
    ({}, {"m.f": "why"}, True),
], ids=["structure/exception-listed", "structure/exception-unlisted", "structure/exception-stale"])
def test_exception_problems(found, allowed, flagged):
    assert bool(exception_problems(found, allowed)) == flagged


OLDER = ["old%d.py" % i for i in range(UP031_OLDER)]
A, GUARD = SCRIPTS + "a.py", SCRIPTS + "guard.py"


@pytest.mark.parametrize("layers, up031, flagged", [
    ({"pure": {"a"}}, [*OLDER, GUARD], False),
    ({"pure": {"a"}, "entry": {"a"}}, OLDER, True),
    ({"pure": {"gone"}}, OLDER, True),
    ({"pure": {"a"}}, [*OLDER[1:], "gone.py"], True),
    ({"pure": {"a"}}, [*OLDER, A], True),
    ({"pure": {"a"}}, OLDER[1:], True),
], ids=["structure/lists-ok", "structure/lists-two-layers", "structure/lists-layer-gone",
        "structure/lists-file-gone", "structure/lists-one-more", "structure/lists-one-less"])
def test_list_problems(layers, up031, flagged):
    assert bool(list_problems(layers, up031, [*OLDER, A, GUARD])) == flagged


@pytest.mark.parametrize("diagram, flagged", [
    ('b["high: b.py and the others"] --> a["low: a.py"]', False),
    ('a["low: a.py"] --> b["high: b.py"]', True),
    ('b["high: b.py"]', True),
    ('b["high: a.py"] --> a["low: a.py"]', True),
], ids=["structure/diagram-ok", "structure/diagram-order", "structure/diagram-layer-missing",
        "structure/diagram-wrong-layer"])
def test_diagram_problems(diagram, flagged):
    assert bool(diagram_problems({"low": {"a"}, "high": {"b", "c"}}, diagram)) == flagged


@pytest.mark.checks("structure/ruff-patterns")
def test_up031_files():
    config = {"lint": {"per-file-ignores": {"a/{b,c/d}.py": ["UP031"], "e.py": ["T20", "UP031"], "f.py": ["T20"]}}}
    assert list(up031_files(config)) == ["a/b.py", "a/c/d.py", "e.py"]
