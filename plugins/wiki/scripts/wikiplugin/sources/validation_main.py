"""validation_main.py: a command line for validation.py, permissions.py and
settings_json.py. It is a seam for the tests, called in-process with these
arguments; its edge cases are recorded in tests/fixtures/lib-source/
(tests/scripts/sources/test_validation_main.py).

  [--plugin DIR] validate-contract FILE     errors on stderr, exit 0|1
  [--plugin DIR] validate-instance ROOT KEY errors on stderr, exit 0|1
  [--plugin DIR] needed-rules ROOT          "<list>\t<rule>\t<as written>"
  [--plugin DIR] settings-rules FILE        "<list>\t<rule>", or ERROR line, exit 1
  [--plugin DIR] missing-rules ROOT FILE    "<list>\t<rule>" the settings lack

--plugin names the plugin folder (default: this module's). Exit 3: an
internal error (a bug, an unreadable settings file, or a Git Bash path on
Windows), never "invalid". Exit 1 from needed-rules and missing-rules: the
wiki's bindings name one connector under its local and its cloud name
(BindingMixError), message on stderr.
"""

from __future__ import annotations

from wikiplugin.guard import contract
from wikiplugin.shared import connectors, sourcelib, validation
from wikiplugin.sources import permissions, settings_json


def _validated(op: str, args: list[str], plugin: str) -> list[str] | None:
    """The errors a validate command finds; None for any other command."""
    if op == "validate-contract" and len(args) == 1:
        return validation.contract_errors(sourcelib.native(args[0]))
    if op == "validate-instance" and len(args) == 2:
        return validation.instance_errors(sourcelib.native(args[0]), args[1], plugin)
    return None


def _main(argv: list[str]) -> int:
    given, argv = contract.plugin_arg(argv)
    op, args = (argv[0], argv[1:]) if argv else ("", [])
    plugin = sourcelib.native(contract.PLUGIN if given is None else given)
    errs = _validated(op, args, plugin)
    if errs is not None:
        for ln in errs:
            sourcelib.err(ln)
        return 1 if errs else 0
    if op == "needed-rules" and len(args) == 1:
        for ln in permissions.needed_rules(sourcelib.native(args[0]), plugin):
            sourcelib.out(ln)
        return 0
    if op == "missing-rules" and len(args) == 2:
        for lst, r in permissions.settings_check(sourcelib.native(args[0]), plugin, sourcelib.native(args[1]))[0]:
            sourcelib.out(f"{lst}\t{r}")
        return 0
    if op == "settings-rules" and len(args) == 1:
        with open(sourcelib.native(args[0]), "rb") as fh:
            text = fh.read().decode("utf-8", errors="surrogateescape")
        rules, e = settings_json.settings_rules(text)
        if e is not None:
            sourcelib.out("ERROR\t" + e)
            return 1
        for ln in rules:
            sourcelib.out(ln)
        return 0
    sourcelib.err("usage: see the docstring of validation_main.py")
    return 2


def main(argv: list[str]) -> int:
    # BindingMixError: the wiki's bindings, not a bug; an internal error is never "invalid".
    return sourcelib.run_main("validation_main", _main, argv, refusals=(connectors.BindingMixError,))
