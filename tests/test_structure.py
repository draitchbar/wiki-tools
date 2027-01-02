"""The code's structure (docs/adr.md, 16, 29 and 30), read from the syntax tree
of every tracked .py under plugins/ and scripts/:

1. a module of the plugin's package imports only its own folder of FOLDERS or
   a lower one, for types too; wrapperlib.py only guard/ and shared/; a
   wrapper only wrapperlib and its own folder; the wiki-context-mcp plugin's
   server only its own wc_*.py; scripts/ none of the plugin;
2. a pure module (PURE, every model, view, *_model and *_view) does no I/O,
   and its own test file, which it has unless UNTESTED lists it, uses no
   files, processes or patches;
3. no function changes a list, dict or set bound at module level;
4. no function changes one of its parameters;
5. in a module that isn't on ruff.toml's UP031 lists, only `main`, `_main` and
   `op_*` write output;
6. in the plugin's scripts only wiki.py touches sys.path, and only it and
   guard.py have a `__main__` block;
7. no modules import each other in a circle; those of IMPORTS_LATER do so
   inside a function;
8. the package is imported in one form, `from wikiplugin.<folder> import
   <module>` or `from wikiplugin.<folder>.<module> import <name>`, a
   module's alias is `<folder>_<module>`, and each folder's __init__.py is
   empty;
9. every name in these lists exists, an entry that is no longer needed
   fails, and docs/dev/architecture.md's diagram draws FOLDERS;
10. the plugin's scripts are tested in tests/scripts/, which has FOLDERS and
   no others, a pure module in its own folder there; pytest.ini puts each of
   them on the import path.

Not seen: an alias of a parameter or of module state, a parameter after the
function rebinds it, `p += [...]`, a change made by a called function or to a
lambda's own parameter; state bound inside a module-level `if` or `try`, on a
class or in another module, or changed by a module-level lambda; I/O through
an object passed in (allowed: the caller chose it) or a builtin fetched with
getattr, an import by string; output by os.write, logging, a child process or
a helper imported from elsewhere than sourcelib or wrapperlib; files a pure
module's test reaches through other names than IMPURE_TEST_NAMES; sys.path
reached through another module or by string, a `__main__` block that compares
with a variable."""

import ast
import configparser
import graphlib
import re
import tomllib
from pathlib import Path

import pytest

from conftest import FEWEST_SCRIPTS, TESTS, module_files, posix
from test_code_size import modules
from test_docs import DIAGRAM, PART, PARTS

REPO = TESTS.parent
SCRIPTS = "plugins/wiki/scripts/"
SOURCES = "plugins/wiki/sources/"
SERVER = "plugins/wiki-context-mcp/server/"

PACKAGE = "wikiplugin"
# Of the package, lowest first.
FOLDERS = ("guard", "shared", "ontology", "lint", "save", "sources", "ingest", "session", "setup")
WRAPPERLIB_MAY = ("guard", "shared")
# The one alias that isn't <folder>_<module>.
OTHER_ALIASES = {("guard", "contract"): "C"}
# The pure modules whose name doesn't say so.
PURE = {"wikiplugin.guard.hookjson", "wikiplugin.ontology.filters", "wikiplugin.ontology.migrate_lines",
        "wikiplugin.ontology.migrate_links", "wikiplugin.ontology.rules", "wikiplugin.save.merge_rules",
        "wikiplugin.shared.callform", "wikiplugin.shared.pagefacts", "wikiplugin.shared.wikitext"}
# The pure modules without a test file of their own: their commands' tests cover them.
UNTESTED = {"record_view", "wikiplugin.guard.hookjson", "wikiplugin.ontology.check_view",
            "wikiplugin.ontology.graph_view", "wikiplugin.ontology.migrate_links", "wikiplugin.ontology.migrate_view",
            "wikiplugin.ontology.query_view", "wikiplugin.ontology.rules"}
# What imports, inside a function, a module that imports it.
IMPORTS_LATER = {"wikiplugin.ontology.ontology": "its subcommands, each loaded only when it runs",
                 "wikiplugin.save.save": "the merge, loaded only when a save needs one"}
# The standard library a pure module may use: no I/O, no clock, no environment.
PURE_STDLIB = {"__future__", "collections", "dataclasses", "difflib", "enum", "functools", "heapq", "itertools",
               "json", "re", "types", "typing", "unicodedata"}
IMPURE_NAMES = {"breakpoint", "print", "open", "input", "exec", "eval", "__import__"}
IMPURE_TEST_NAMES = {"tmp_path", "tmp_path_factory", "tmpdir", "monkeypatch", "mock", "subprocess", "call_main"}
MUTATORS = {"add", "append", "appendleft", "clear", "difference_update", "discard", "extend", "extendleft",
            "insert", "intersection_update", "move_to_end", "pop", "popitem", "popleft", "remove", "reverse",
            "rotate", "setdefault", "sort", "subtract", "symmetric_difference_update", "update"}
OUTPUT = {"out", "err", "note"}

# Files below SCRIPTS: what sets sys.path, and what answers when started as a
# file (guard.py without its block would exit 0 and say nothing).
SETS_SYS_PATH = {"wiki.py"}
STARTS = {"wiki.py", "wikiplugin/guard/guard.py"}

# The exceptions to checks 3 to 5, "file:name": why. For check 3 the name
# is the state's, for 4 and 5 the function's.
_CACHE = "a cache: read once per process"
_WRITES = "writes its findings until it returns them (docs/plans/code-size.md, phase 4)"
_GUARD = "the guard's code isn't rewritten for style (docs/adr.md, 16)"
ALLOWED = {SCRIPTS + name: why for name, why in {
    "wikiplugin/guard/contract.py:_cache": _CACHE,
    "wikiplugin/guard/guard.py:_DENY_PATTERNS": _CACHE,
    "wikiplugin/shared/connectors.py:_pairs": _CACHE,
    "wikiplugin/shared/sourcelib.py:_shown": "the paths native() converted, shown again as the user gave them",
    "wikiplugin/shared/sourcelib.py:_sink": "err()'s redirect while quietly() runs, which puts it back",
    "wikiplugin/shared/wiki_settings.py:_cloud": _CACHE,
    "wikiplugin/shared/sourcelib.py:out": "the scripts' shared write to stdout",
    "wikiplugin/shared/sourcelib.py:err": "the scripts' shared write to stderr",
    "wikiplugin/shared/sourcelib.py:run_main": "the shared edge of every main: flushes what it wrote",
    "wikiplugin/shared/validation.py:validate_contract": _WRITES,
    "wikiplugin/shared/validation.py:validate_instance": _WRITES,
    "wikiplugin/guard/guard.py:Sources.add_deny": _GUARD,
    "wikiplugin/guard/guard.py:Sources.add_settings": _GUARD,
    "wikiplugin/guard/guard.py:_iter_words": _GUARD,
    "wikiplugin/guard/guard.py:decide": _GUARD,
}.items()}

# The modules on ruff.toml's UP031 lists for good, and the older ones: names
# only leave.
UP031_KEPT = {"scripts/pii_check.py", SCRIPTS + "wiki.py",
              *(f"{SCRIPTS}wikiplugin/guard/{name}.py" for name in ("contract", "copilot", "guard", "hookjson"))}
UP031_OLDER = {
    SCRIPTS + "wrapperlib.py",
    *(f"{SCRIPTS}wikiplugin/{name}.py" for name in (
        "ingest/decode_download", "ingest/expand_saved", "ingest/file_snapshot", "ingest/ocr", "save/merge",
        "save/merge_rules", "save/save", "session/cloud_update", "session/start", "setup/copilot_allows",
        "shared/wiki_settings", "sources/install_source", "sources/reader_checks",
        "sources/readers", "sources/sources", "sources/sync_status")),
    *(f"{SOURCES}{name}.py" for name in (
        "codebase/gh", "codebase/git", "codebase/gitcite", "codebase/gitgrep", "codebase/gitrepo",
        "local-folder/read"))}


def module_name(path):
    """The name a file is imported by: wikiplugin.lint.model, else its stem."""
    name = path.removesuffix(".py")
    return name.removeprefix(SCRIPTS).replace("/", ".") if path.startswith(SCRIPTS) else name.rsplit("/", 1)[-1]


def folder(path):
    return path.rpartition("/")[0]


def is_pure(name):
    return name in PURE or re.search(r"(?:^|[._])(?:model|view)$", name) is not None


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


def imports(nodes):
    """The names of the modules these nodes import: the plugin's in full
    (wikiplugin.lint.model, whichever way it is imported), others' top name."""
    found = set()
    for n in nodes:
        if isinstance(n, ast.Import):
            found |= {a.name for a in n.names}
        elif isinstance(n, ast.ImportFrom):
            found |= {".".join(filter(None, (n.module, a.name))) for a in n.names}
    return {".".join(name.split(".")[:3 if name.split(".")[0] == PACKAGE else 1]) for name in found}


def deferred_nodes(tree):
    """The nodes inside functions, run later than the module's import."""
    return [n for _, fn in functions(tree) for n in runtime_nodes(fn)]


def load_nodes(tree):
    """The nodes that run when the module is imported."""
    later = {id(n) for n in deferred_nodes(tree)}
    return [n for n in runtime_nodes(tree) if id(n) not in later]


def importable(path, paths):
    """The repo's modules this file may import, or None where no rule places it."""
    names = {module_name(p) for p in paths}
    beside = {module_name(p) for p in paths if folder(p) == folder(path)}
    if path.startswith(SERVER):
        return {s for s in beside if s.startswith("wc_")}
    if path.startswith(SOURCES):
        return beside | {"wrapperlib"}
    if path.startswith("scripts/"):
        return beside
    at = re.fullmatch(PACKAGE + r"/(\w+)/\w+\.py", path.removeprefix(SCRIPTS))
    if at and at[1] in FOLDERS:
        below = FOLDERS[:FOLDERS.index(at[1]) + 1]
    else:
        below = {SCRIPTS + "wiki.py": FOLDERS, SCRIPTS + "wrapperlib.py": WRAPPERLIB_MAY}.get(path)
    return None if below is None else {n for n in names if n.split(".")[0] == PACKAGE and n.split(".")[1] in below}


def folder_problems(path, text, paths):
    may = importable(path, paths)
    if may is None:
        return ["%s: in no folder of FOLDERS" % path]
    ours = {n for n in imports(ast.walk(ast.parse(text)))
            if n.split(".")[0] == PACKAGE or n in {module_name(p) for p in paths}}
    return ["%s: imports %s, from a higher folder or another part of the repo" % (path, n) for n in sorted(ours - may)]


def form_problems(path, text):
    """The imports of the package that aren't in its one form."""
    bad = []
    for n in ast.walk(ast.parse(text)):
        if isinstance(n, ast.ImportFrom):
            parts = (n.module or "").split(".")
            wrong = bool(n.level) or (parts[0] == PACKAGE and (
                len(parts) not in (2, 3) or any(a.name == "*" for a in n.names)
                or len(parts) == 2 and any(a.asname not in (None, parts[1] + "_" + a.name, OTHER_ALIASES.get((parts[1], a.name)))
                                           for a in n.names)))
        else:
            wrong = isinstance(n, ast.Import) and any(a.name.split(".")[0] == PACKAGE for a in n.names)
        if wrong:
            bad.append("%s:%d: import it as `from %s.<folder> import <module>`, an alias as <folder>_<module>" % (
                path, n.lineno, PACKAGE))
    return bad


def import_graph(texts, nodes):
    """{module: the package's modules it imports in the nodes that nodes(tree) gives}."""
    return {module_name(path): {n for n in imports(nodes(ast.parse(text))) if n.split(".")[0] == PACKAGE}
            for path, text in texts.items() if path.startswith(SCRIPTS)}


def reached(graph, start):
    found, todo = set(), [start]
    while todo:
        new = graph.get(todo.pop(), set()) - found
        found |= new
        todo.extend(new)
    return found


def load_cycle(texts):
    """The modules that import each other in a circle when loaded, or []."""
    try:
        graphlib.TopologicalSorter(import_graph(texts, load_nodes)).prepare()
    except graphlib.CycleError as e:
        return e.args[1]
    return []


def later_importers(texts):
    """The modules that import, inside a function, one that reaches them."""
    whole = import_graph(texts, runtime_nodes)
    return {name for name, found in import_graph(texts, deferred_nodes).items()
            if any(name == n or name in reached(whole, n) for n in found)}


def purity_problems(path, text):
    """What a pure module may not do."""
    tree = ast.parse(text)
    bad = ["%s: imports %s, not pure" % (path, n) for n in sorted(imports(runtime_nodes(tree)) - PURE_STDLIB)
           if not is_pure(n)]
    return bad + ["%s:%d: uses %s" % (path, n.lineno, n.id) for n in ast.walk(tree)
                  if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load) and n.id in IMPURE_NAMES]


def unit_test_names(name):
    """The names a pure module's own test file may have."""
    parts = name.split(".")[-2:]
    return ["test_%s.py" % "_".join(parts), "test_%s.py" % parts[-1]]


def own_folder(name):
    """The folder below tests/ where a pure module's own test file goes."""
    parts = name.split(".")
    return "scripts/" + parts[1] if parts[0] == PACKAGE else "."


def placement_problems(files, pure):
    """Test files (paths below tests/) in a folder that isn't one of FOLDERS or
    is missing, and those of the modules `pure` outside their module's folder."""
    at = {f.rpartition("/")[2]: f.rpartition("/")[0] or "." for f in files}
    allowed = {".", "scripts", *("scripts/" + f for f in FOLDERS)}
    return ([f"{d}/{name}: no folder for tests" for name, d in at.items() if d not in allowed]
            + [f"{d}: holds no tests" for d in sorted(allowed - set(at.values()))]
            + [f"{at[t]}/{t}: belongs in {own_folder(name)}/" for name in pure for t in dict.fromkeys(unit_test_names(name))
               if t in at and at[t] != own_folder(name)])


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
    """{"file:function": what it changes}."""
    found = {}
    for name, fn in functions(ast.parse(text)):
        bound = bindings(fn)
        for line, changed in changes(fn):
            if changed in parameters(fn) and line <= bound.get(changed, line):
                found[f"{path}:{name}"] = "%s:%d: %s() changes its parameter %s" % (path, line, name, changed)
    return found


def state_changes(path, text):
    """{"file:state": where a function changes it}."""
    tree = ast.parse(text)
    state = {t.id for n in tree.body if isinstance(n, (ast.Assign, ast.AnnAssign))
             for t in ast.walk(n) if isinstance(t, ast.Name) and isinstance(t.ctx, ast.Store)}
    return {f"{path}:{changed}": "%s:%d: %s() changes the module's %s" % (path, line, name, changed)
            for name, fn in functions(tree, nested=False)
            for line, changed in changes(fn, parameters(fn) | set(bindings(fn))) if changed in state}


def output_names(tree):
    """The names that write output here, and {module: the attributes that do}."""
    of = {"wikiplugin.shared.sourcelib": OUTPUT, "wrapperlib": OUTPUT, "sys": {"stdout", "stderr"}}
    names, holders = {"print"}, {"sys": of["sys"]}
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            holders.update({a.asname or a.name: of[a.name] for a in n.names if a.name in of})
        elif isinstance(n, ast.ImportFrom):
            full = {a.asname or a.name: f"{n.module}.{a.name}" for a in n.names}
            holders.update({name: of[module] for name, module in full.items() if module in of})
            names |= {a.asname or a.name for a in n.names if a.name in of.get(n.module, ())}
    return names, holders


def output_places(path, text):
    """{"file:function": the output it writes, though it is no controller}."""
    tree = ast.parse(text)
    names, holders = output_names(tree)
    owner = {id(n): name for name, fn in functions(tree, nested=False) for n in ast.walk(fn)}
    found = {}
    for n in ast.walk(tree):
        writes = (isinstance(n, ast.Name) and n.id in names) or (
            isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.attr in holders.get(n.value.id, ()))
        name = owner.get(id(n), "<module>")
        if writes and name not in ("main", "_main") and not name.startswith("op_"):
            found[f"{path}:{name}"] = "%s:%d: %s writes output: leave it to main or op_*" % (path, n.lineno, name)
    return found


def exception_problems(found, allowed):
    """The hits, {name: message}, not in allowed, and its entries without a hit."""
    return [m for name, m in sorted(found.items()) if name not in allowed] + [
        "ALLOWED: %s no longer needs its entry" % name for name in sorted(set(allowed) - set(found))]


def touches_sys_path(text):
    tree = ast.parse(text)
    names = {a.asname or a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names if a.name == "sys"}
    return any(
        isinstance(n, ast.Attribute) and n.attr == "path" and isinstance(n.value, ast.Name) and n.value.id in names
        or isinstance(n, ast.ImportFrom) and n.module == "sys" and any(a.name == "path" for a in n.names)
        for n in ast.walk(tree))


def has_main_block(text):
    return any(isinstance(n, ast.Compare) and any(isinstance(c, ast.Constant) and c.value == "__main__"
                                                  for c in (n.left, *n.comparators)) for n in ast.walk(ast.parse(text)))


def up031_files(config):
    """The files ruff.toml's per-file-ignores exempt from UP031."""
    for pattern, rules in config["lint"]["per-file-ignores"].items():
        if "UP031" in rules:
            head, _, rest = pattern.partition("{")
            middle, _, tail = rest.partition("}")
            yield from (head + name + tail for name in middle.split(","))


def list_problems(modules, up031, paths):
    """modules: {list: the module names in it}."""
    exempt, known = set(up031), {module_name(p) for p in paths}
    bad = ["%s: no file for %s" % (name, n) for name, listed in modules.items() for n in sorted(set(listed) - known)]
    bad += ["ruff.toml, UP031: no file %s" % f for f in up031 if f not in paths]
    bad += ["ruff.toml, UP031: %s is no older module: a new one takes f-strings" % n
            for n in sorted(exempt - UP031_KEPT - UP031_OLDER)]
    return bad + ["UP031_OLDER: %s left ruff.toml's list, take it off here too" % n
                  for n in sorted(UP031_OLDER - exempt)]


def diagram_problems(folders, diagram):
    """The diagram has one node per folder, `["name/: module.py, ..."]`, highest
    first, given {folder: its modules}, lowest first."""
    nodes = re.findall(r'\["(\w+)/: ([^"]+)"\]', diagram)
    if [name for name, _ in nodes] != list(reversed(folders)):
        return ["the folders diagram draws %s, not %s" % ([name for name, _ in nodes], list(reversed(folders)))]
    return ["the folders diagram puts %s in %s" % (m, name) for name, text in nodes
            for m in re.findall(r"(\w+)\.py", text) if m not in folders[name]]


@pytest.fixture(scope="module")
def code():
    """{path: text} of the modules checked."""
    return {p: (REPO / p).read_text(encoding="utf-8") for p in modules() if not p.endswith("/__init__.py")}


@pytest.fixture(scope="module")
def plugin_code(code):
    return {p: text for p, text in code.items() if p.startswith(SCRIPTS)}


@pytest.fixture(scope="module")
def up031():
    return list(up031_files(tomllib.loads((REPO / "ruff.toml").read_text(encoding="utf-8"))))


@pytest.mark.checks("structure/files-found")
def test_scan_finds_the_modules(code, plugin_code):
    assert len(plugin_code) >= FEWEST_SCRIPTS
    assert {SCRIPTS + "wiki.py", SOURCES + "codebase/git.py", SERVER + "wc_git.py", "scripts/pii_check.py"} <= set(code)


@pytest.mark.checks("structure/folders")
def test_modules_import_downwards(code):
    bad = [p for path, text in code.items() for p in folder_problems(path, text, code)]
    assert not bad, "\n".join(bad)


@pytest.mark.checks("structure/one-import-form")
def test_one_import_form(plugin_code):
    bad = [p for path, text in plugin_code.items() for p in form_problems(path, text)]
    assert not bad, "\n".join(bad)


@pytest.mark.checks("structure/empty-inits")
def test_inits_are_empty():
    package = REPO / SCRIPTS / PACKAGE
    inits = {(package / f / "__init__.py").resolve() for f in (".", *FOLDERS)}
    assert {f.resolve() for f in package.rglob("__init__.py")} == inits
    assert [f for f in inits if f.stat().st_size] == []


@pytest.mark.checks("structure/no-load-cycle")
def test_no_cycle_at_load_time(plugin_code):
    assert load_cycle(plugin_code) == []


@pytest.mark.checks("structure/later-imports")
def test_listed_cycles_only(plugin_code):
    assert later_importers(plugin_code) == set(IMPORTS_LATER)


@pytest.mark.checks("structure/pure-modules")
def test_pure_modules_are_pure(code):
    bad = [p for path, text in code.items() if is_pure(module_name(path)) for p in purity_problems(path, text)]
    assert not bad, "\n".join(bad)


@pytest.mark.checks("structure/pure-tests")
def test_pure_modules_have_unit_tests(code):
    found = {f.name: f for f in module_files().values()}
    tests = {name: [found[t] for t in unit_test_names(name) if t in found]
             for name in map(module_name, code) if is_pure(name)}
    assert {name for name, files in tests.items() if not files} == UNTESTED
    bad = [p for files in tests.values() for f in files
           for p in unit_test_problems(f.name, f.read_text(encoding="utf-8"))]
    assert not bad, "\n".join(bad)


@pytest.mark.checks("structure/test-folders")
def test_tests_are_in_their_folders(code):
    files = [posix(f.relative_to(TESTS)) for f in module_files().values()]
    bad = placement_problems(files, [name for name in map(module_name, code) if is_pure(name)])
    assert not bad, "\n".join(bad)


@pytest.mark.checks("structure/test-import-path")
def test_import_path_has_every_test_folder():
    ini = configparser.ConfigParser()
    ini.read(TESTS / "pytest.ini", encoding="utf-8")
    assert sorted(ini["pytest"]["pythonpath"].split()) == sorted([".", "scripts", *("scripts/" + f for f in FOLDERS)])


@pytest.mark.checks("structure/state-parameters-output")
def test_only_the_allowed_exceptions(code, up031):
    found = {}
    for path, text in code.items():
        found |= state_changes(path, text) | parameter_changes(path, text)
        if path not in up031:
            found |= output_places(path, text)
    bad = exception_problems(found, ALLOWED)
    assert not bad, "\n".join(bad)


@pytest.mark.checks("structure/one-entry-point")
def test_one_entry_point(plugin_code):
    scripts = {path.removeprefix(SCRIPTS): text for path, text in plugin_code.items()}
    assert {name for name, text in scripts.items() if touches_sys_path(text)} == SETS_SYS_PATH
    assert {name for name, text in scripts.items() if has_main_block(text)} == STARTS


@pytest.mark.checks("structure/lists-true")
def test_lists_are_true(code, up031):
    bad = list_problems({"PURE": PURE, "UNTESTED": UNTESTED, "IMPORTS_LATER": IMPORTS_LATER}, up031, code)
    assert not bad, "\n".join(bad)


@pytest.mark.checks("structure/folders-diagram")
def test_folders_diagram(plugin_code):
    folders = {f: {module_name(p).rsplit(".", 1)[1] for p in plugin_code if folder(p) == SCRIPTS + PACKAGE + "/" + f}
               for f in FOLDERS}
    page = (REPO / PARTS["folders"]).read_text(encoding="utf-8")
    drawn = [d for d in DIAGRAM.findall(page) if "folders" in PART.findall(d)]
    assert [diagram_problems(folders, d) for d in drawn] == [[]]


# Each check on made-up text: hits and near misses.
READ, FAR = SOURCES + "a/read.py", SOURCES + "b/far.py"
IN = SCRIPTS + PACKAGE + "/"
CORE, LINT, PII = IN + "shared/sourcelib.py", IN + "lint/lint.py", "scripts/pii_check.py"
CONTRACT, MODEL, WRAPPERLIB = IN + "guard/contract.py", IN + "lint/model.py", SCRIPTS + "wrapperlib.py"
WC_ENTRY, WC_GIT = SERVER + "wiki_context.py", SERVER + "wc_git.py"
PATHS = [READ, SOURCES + "a/near.py", FAR, CORE, LINT, PII, CONTRACT, MODEL, WRAPPERLIB, SCRIPTS + "wiki.py",
         WC_ENTRY, WC_GIT, SERVER + "wc_pages.py"]


@pytest.mark.parametrize("path, text, flagged", [
    pytest.param(LINT, "import os\nfrom wikiplugin.shared import sourcelib\nfrom wikiplugin.guard.contract import x",
                 False, id="structure/import-lower"),
    pytest.param(LINT, "from wikiplugin.lint import model as lint_model", False, id="structure/import-own-folder"),
    pytest.param(CORE, "from wikiplugin.lint import lint", True, id="structure/import-higher"),
    pytest.param(CORE, "from wikiplugin.lint.model import Page", True, id="structure/import-higher-name"),
    pytest.param(CORE, "import wikiplugin.lint.model", True, id="structure/import-higher-plain"),
    pytest.param(CORE, "def f():\n    from wikiplugin.lint import lint", True, id="structure/import-in-function"),
    pytest.param(CORE, "if TYPE_CHECKING:\n    from wikiplugin.lint.model import Page", True,
                 id="structure/import-types"),
    pytest.param(CONTRACT, "if TYPE_CHECKING:\n    from wikiplugin.shared import sourcelib", True,
                 id="structure/import-guard-side"),
    pytest.param(LINT, "import far", True, id="structure/import-wrapper"),
    pytest.param(LINT, "import wiki", True, id="structure/import-entry"),
    pytest.param(SCRIPTS + "wiki.py", "from wikiplugin.lint import lint", False, id="structure/entry-imports-any"),
    pytest.param(SCRIPTS + "new.py", "", True, id="structure/module-in-no-folder"),
    pytest.param(IN + "new.py", "", True, id="structure/module-beside-the-folders"),
    pytest.param(IN + "new/new.py", "", True, id="structure/module-in-unlisted-folder"),
    pytest.param(IN + "lint/deep/new.py", "", True, id="structure/module-too-deep"),
    pytest.param(WRAPPERLIB, "from wikiplugin.shared import sourcelib\nfrom wikiplugin.guard import contract", False,
                 id="structure/wrapperlib-shared"),
    pytest.param(WRAPPERLIB, "from wikiplugin.lint import lint", True, id="structure/wrapperlib-feature"),
    pytest.param(READ, "import wrapperlib, near", False, id="structure/wrapper-own-folder"),
    pytest.param(READ, "import far", True, id="structure/wrapper-other-folder"),
    pytest.param(READ, "from wikiplugin.shared import sourcelib", True, id="structure/wrapper-core"),
    pytest.param(READ, "from wikiplugin import shared", True, id="structure/wrapper-core-folder"),
    pytest.param(READ, "import wikiplugin", True, id="structure/wrapper-core-package"),
    pytest.param(WC_GIT, "import os\nfrom wc_pages import Commit", False, id="structure/wc-beside"),
    pytest.param(WC_ENTRY, "if sys.version_info >= FLOOR:\n    import wc_git, wc_pages", False,
                 id="structure/wc-entry-imports-wc"),
    pytest.param(WC_GIT, "import wrapperlib", True, id="structure/wc-wrapperlib"),
    pytest.param(WC_GIT, "import read", True, id="structure/wc-wrapper"),
    pytest.param(WC_GIT, "import wiki_context", True, id="structure/wc-imports-entry"),
    pytest.param(WC_GIT, "from wikiplugin.shared import sourcelib", True, id="structure/wc-core"),
    pytest.param(READ, "import wc_pages", True, id="structure/wrapper-imports-wc"),
    pytest.param(CORE, "import wc_pages", True, id="structure/core-imports-wc"),
    pytest.param(PII, "import os", False, id="structure/repo-script"),
    pytest.param(PII, "from wikiplugin.guard import contract", True, id="structure/repo-script-plugin"),
])
def test_folder_problems(path, text, flagged):
    assert bool(folder_problems(path, text, PATHS)) == flagged


@pytest.mark.parametrize("text, flagged", [
    ("import re\nfrom wikiplugin.shared import pagelib, sourcelib\nfrom wikiplugin.shared.sourcelib import Die as D",
     False),
    ("from wikiplugin.lint import model as lint_model\nfrom wikiplugin.guard import contract as C", False),
    ("from wikiplugin.lint import model as m", True),
    ("from wikiplugin.shared import contract as C", True),
    ("import wikiplugin.lint.model", True),
    ("def f():\n    from wikiplugin import lint", True),
    ("from . import model", True),
    ("from ..shared import sourcelib", True),
    ("from wikiplugin.lint.model import *", True),
], ids=["structure/form-plain", "structure/form-alias", "structure/form-other-alias", "structure/form-alias-elsewhere",
        "structure/form-import",
        "structure/form-folder", "structure/form-relative", "structure/form-relative-up", "structure/form-star"])
def test_form_problems(text, flagged):
    assert bool(form_problems(LINT, text)) == flagged


GUARD, COPILOT = IN + "guard/guard.py", IN + "guard/copilot.py"
TO_COPILOT = "from wikiplugin.guard import copilot as guard_copilot"
TO_GUARD = "from wikiplugin.guard.guard import Context"


@pytest.mark.parametrize("guard, copilot, at_load, later", [
    (TO_COPILOT, "if TYPE_CHECKING:\n    " + TO_GUARD, False, set()),
    (TO_COPILOT, TO_GUARD, True, set()),
    (TO_COPILOT, "try:\n    %s\nexcept ImportError:\n    pass" % TO_GUARD, True, set()),
    (TO_COPILOT, "def f():\n    " + TO_GUARD, False, {"wikiplugin.guard.copilot"}),
], ids=["structure/cycle-types-only", "structure/cycle-at-load", "structure/cycle-in-try",
        "structure/cycle-in-function"])
def test_cycles(guard, copilot, at_load, later):
    texts = {GUARD: guard, COPILOT: copilot}
    assert bool(load_cycle(texts)) == at_load
    assert later_importers(texts) == later


WIKITEXT = IN + "shared/wikitext.py"


@pytest.mark.parametrize("text, flagged", [
    ("import re\nfrom wikiplugin.guard.hookjson import lower\nfrom collections.abc import Set", False),
    ("from wikiplugin.lint import model as lint_model", False),
    ("import os", True),
    ("import datetime", True),
    ("from wikiplugin.guard import contract", True),
    ("if TYPE_CHECKING:\n    from wikiplugin.ontology import query", False),
    ("def f():\n    print(1)", True),
    ("def f(p):\n    return map(print, p)", True),
    ("def f(p):\n    p.open()", False),
], ids=["structure/pure-imports", "structure/pure-imports-model", "structure/pure-io", "structure/pure-clock",
        "structure/pure-imports-impure", "structure/pure-types-only", "structure/pure-print",
        "structure/pure-print-passed", "structure/pure-method-named-open"])
def test_purity_problems(text, flagged):
    assert bool(purity_problems(WIKITEXT, text)) == flagged


@pytest.mark.parametrize("path, pure", [
    (WIKITEXT, True),
    (MODEL, True),
    (IN + "setup/wiki_check_view.py", True),
    (SOURCES + "a/record_view.py", True),
    (LINT, False),
    (IN + "save/remodel.py", False),
], ids=["structure/pure-listed", "structure/pure-model", "structure/pure-suffix", "structure/pure-wrapper-view",
        "structure/pure-command", "structure/pure-near-miss"])
def test_is_pure(path, pure):
    assert is_pure(module_name(path)) == pure


@pytest.mark.checks("structure/unit-test-names")
def test_unit_test_names():
    assert unit_test_names(module_name(MODEL)) == ["test_lint_model.py", "test_model.py"]
    assert unit_test_names(module_name(WC_GIT)) == ["test_wc_git.py", "test_wc_git.py"]


PLACED = ["test_wiki_context_git.py", "scripts/test_wiki.py", "scripts/lint/test_lint_model.py",
          *(f"scripts/{f}/test_{f}.py" for f in FOLDERS)]


@pytest.mark.parametrize("files, problems", [
    (PLACED, []),
    ([*PLACED, "scripts/view/test_new.py"], ["scripts/view/test_new.py: no folder for tests"]),
    ([*PLACED, "scripts/lint/deep/test_new.py"], ["scripts/lint/deep/test_new.py: no folder for tests"]),
    ([f for f in PLACED if f != "scripts/save/test_save.py"], ["scripts/save: holds no tests"]),
    ([*PLACED, "test_lint_view.py"], ["./test_lint_view.py: belongs in scripts/lint/"]),
    ([*PLACED, "scripts/shared/test_lint_view.py"], ["scripts/shared/test_lint_view.py: belongs in scripts/lint/"]),
    ([*PLACED, "scripts/lint/test_record_view.py"], ["scripts/lint/test_record_view.py: belongs in ./"]),
], ids=["structure/tests-placed", "structure/tests-unlisted-folder", "structure/tests-too-deep",
        "structure/tests-empty-folder", "structure/tests-pure-at-top", "structure/tests-pure-other-folder",
        "structure/tests-wrapper-in-scripts"])
def test_placement_problems(files, problems):
    assert placement_problems(files, ["wikiplugin.lint.model", "wikiplugin.lint.view", "record_view"]) == problems


@pytest.mark.checks("structure/test-names-unique")
def test_test_names_are_unique():
    assert set(module_files([Path("a/test_a.py"), Path("b/test_b.py")])) == {"test_a", "test_b"}
    with pytest.raises(AssertionError):
        module_files([Path("a/test_a.py"), Path("b/test_a.py")])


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
    ("S = {}\ndef f():\n    S[1] = 2", {"S"}),
    ("S: list = []\nclass C:\n    def f(self):\n        S.append(1)", {"S"}),
    ("S = set()\ndef f():\n    def g():\n        S.add(1)", {"S"}),
    ("S = {}\nS[1] = 2\ndef f():\n    return S.get(1), S[1]", set()),
    ("S = {}\ndef f():\n    S = {}\n    S[1] = 2", set()),
    ("S = {}\ndef f(S):\n    def g():\n        S.clear()", set()),
], ids=["structure/state-item", "structure/state-method", "structure/state-nested", "structure/state-read",
        "structure/state-local", "structure/state-parameter"])
def test_state_changes(text, names):
    assert set(state_changes("a/m.py", text)) == {f"a/m.py:{n}" for n in names}


@pytest.mark.parametrize("text, names", [
    ("def f(p):\n    p.append(1)", {"f"}),
    ("def f(*, p):\n    del p[0]", {"f"}),
    ("def f(p):\n    p.x.y = 1", {"f"}),
    ("def f(p):\n    def g():\n        p.add(1)", {"f"}),
    ("class C:\n    def f(self, p):\n        p[0] += 1", {"C.f"}),
    ("def f(p):\n    q = []\n    q.append(p)\n    return sorted(p), p.index(1), p[0]", set()),
    ("def f(p):\n    p = list(p)\n    p.append(1)", set()),
    ("def f(p):\n    def g():\n        p = []\n        p.append(1)", set()),
    ("class C:\n    def f(self):\n        self.x.append(1)", set()),
], ids=["structure/parameter-method", "structure/parameter-item", "structure/parameter-attribute",
        "structure/parameter-in-nested", "structure/parameter-of-method", "structure/parameter-read",
        "structure/parameter-copied", "structure/parameter-shadowed", "structure/parameter-self"])
def test_parameter_changes(text, names):
    assert set(parameter_changes("a/m.py", text)) == {f"a/m.py:{n}" for n in names}


@pytest.mark.parametrize("text, names", [
    ("def f():\n    print(1)", {"f"}),
    ("from wikiplugin.shared import sourcelib as s\ndef f():\n    s.err('')", {"f"}),
    ("from wikiplugin.shared.sourcelib import err as e\ndef f():\n    e('')", {"f"}),
    ("from wrapperlib import note as n\ndef f():\n    n('')", {"f"}),
    ("import sys\nclass C:\n    def main(self):\n        sys.stdout.write('')", {"C.main"}),
    ("print(1)", {"<module>"}),
    ("from wikiplugin.shared import sourcelib\ndef main():\n    sourcelib.out('')\ndef op_a():\n    def g():\n        print(1)", set()),
    ("import sys\nfrom wikiplugin.shared import sourcelib\ndef f(out, err):\n    out.append(err)\n    sourcelib.git(sys.argv)", set()),
], ids=["structure/output-print", "structure/output-err", "structure/output-err-name", "structure/output-note", "structure/output-stdout",
        "structure/output-top-level", "structure/output-controllers", "structure/output-near-miss"])
def test_output_places(text, names):
    assert set(output_places("a/m.py", text)) == {f"a/m.py:{n}" for n in names}


@pytest.mark.parametrize("text, flagged", [
    ("import os, sys\nsys.path.insert(0, os.getcwd())", True),
    ("import sys as s\ndef f():\n    s.path = []", True),
    ("from sys import path", True),
    ("import os, sys\nos.path.join(sys.prefix, 'sys.path')", False),
], ids=["structure/sys-path-insert", "structure/sys-path-alias", "structure/sys-path-from",
        "structure/sys-path-near-miss"])
def test_touches_sys_path(text, flagged):
    assert touches_sys_path(text) == flagged


@pytest.mark.parametrize("text, flagged", [
    ("if __name__ == '__main__':\n    main()", True),
    ("if '__main__' == __name__:\n    main()", True),
    ("'Not a __main__ block.'\nLOG = __name__", False),
], ids=["structure/main-block", "structure/main-block-reversed", "structure/main-block-near-miss"])
def test_has_main_block(text, flagged):
    assert has_main_block(text) == flagged


@pytest.mark.parametrize("found, allowed, flagged", [
    ({"m.f": "x"}, {"m.f": "why"}, False),
    ({"m.f": "x"}, {}, True),
    ({}, {"m.f": "why"}, True),
], ids=["structure/exception-listed", "structure/exception-unlisted", "structure/exception-stale"])
def test_exception_problems(found, allowed, flagged):
    assert bool(exception_problems(found, allowed)) == flagged


OLDER = sorted(UP031_OLDER)
A = IN + "shared/a.py"
ELSEWHERE = IN + "lint/" + OLDER[0].rsplit("/", 1)[1]


@pytest.mark.parametrize("listed, up031, flagged", [
    ({"wikiplugin.shared.a"}, [*OLDER, GUARD], False),
    ({"wikiplugin.lint.a"}, OLDER, True),
    (set(), [*OLDER[1:], "gone.py"], True),
    (set(), [*OLDER, A], True),
    (set(), OLDER[1:], True),
    (set(), [*OLDER, ELSEWHERE], True),
], ids=["structure/lists-ok", "structure/lists-module-elsewhere",
        "structure/lists-file-gone", "structure/lists-one-more", "structure/lists-one-less",
        "structure/lists-same-name-elsewhere"])
def test_list_problems(listed, up031, flagged):
    assert bool(list_problems({"PURE": listed}, up031, [*OLDER, A, GUARD, ELSEWHERE])) == flagged


@pytest.mark.parametrize("diagram, flagged", [
    ('w["wiki.py: starts all"] --> b["high/: b.py and the others"] --> a["low/: a.py"]', False),
    ('a["low/: a.py"] --> b["high/: b.py"]', True),
    ('b["high/: b.py"]', True),
    ('b["high/: a.py"] --> a["low/: a.py"]', True),
], ids=["structure/diagram-ok", "structure/diagram-order", "structure/diagram-folder-missing",
        "structure/diagram-wrong-folder"])
def test_diagram_problems(diagram, flagged):
    assert bool(diagram_problems({"low": {"a"}, "high": {"b", "c"}}, diagram)) == flagged


@pytest.mark.checks("structure/ruff-patterns")
def test_up031_files():
    config = {"lint": {"per-file-ignores": {"a/{b,c/d}.py": ["UP031"], "e.py": ["T20", "UP031"], "f.py": ["T20"]}}}
    assert list(up031_files(config)) == ["a/b.py", "a/c/d.py", "e.py"]
