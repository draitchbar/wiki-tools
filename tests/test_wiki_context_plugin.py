"""The wiki-context-mcp plugin's manifests and agent: the server's command as
Claude Code expands it, run by the real option parser; Copilot's manifest,
which declares no server; and the tools the researcher may use."""

import importlib
import json
import os
import re
import sys

import pytest

from conftest import TESTS, boundary_run, call_main, posix
from test_wiki_context_serve import BILLING, ENTRY, home_env, messages, shop, sizes, texts  # noqa: F401  (fixtures)
from wiki_context_story import built_wiki, wiki_copy  # noqa: F401  (fixtures)

wc_cli, wc_tools, wiki_context = map(importlib.import_module, ("wc_cli", "wc_tools", "wiki_context"))

PLUGIN = TESTS.parent / "plugins" / "wiki-context-mcp"
ROOT = posix(PLUGIN)


def p(id_, *values, **more):
    return pytest.param(*values, id="wc-plugin/" + id_, **more)


def manifest(folder=".claude-plugin"):
    return json.loads((PLUGIN / folder / "plugin.json").read_text(encoding="utf-8"))


def started(options):
    """The server's command line and environment as Claude Code fills them
    in: an array setting joined by commas, an unset one its default, else
    empty. Nothing in them is left unexpanded."""
    declared = manifest()["userConfig"]

    def value(match):
        key = match.group(1)
        if key is None:
            return ROOT
        given = options.get(key, declared[key].get("default", ""))
        return ",".join(given) if isinstance(given, list) else given

    def expanded(text):
        out = re.sub(r"\$\{(?:CLAUDE_PLUGIN_ROOT|user_config\.(\w+))\}", value, text)
        assert "${" not in out, out
        return out

    server = manifest()["mcpServers"]["wiki-context"]
    return ([expanded(word) for word in (server["command"], *server["args"])],
            {name: expanded(text) for name, text in server["env"].items()})


def served_words(options):
    """What the server's script gets."""
    words = started(options)[0]
    script = words.index(ROOT + "/server/wiki_context.py")
    assert words[1:script] == ["-I", "-S", "-X", "utf8"]
    return words[script + 1:]


def setup_of(options):
    parsed = wc_cli.parse(served_words(options))
    assert parsed and parsed[0] == "serve", parsed
    return wc_cli._setup(parsed[1])


@pytest.mark.checks("wc-plugin/virtual-env")
def test_virtual_env():
    """`py` without `-3` runs an activated virtual environment's Python;
    with VIRTUAL_ENV empty it starts the installed one."""
    assert started({})[1] == {"VIRTUAL_ENV": ""}


@pytest.mark.parametrize("given,python", [
    p("python-default", {}, "py"), p("python-given", {"python": "/usr/bin/python3"}, "/usr/bin/python3"),
])
def test_python(given, python):
    assert started(given)[0][0] == python


@pytest.mark.checks("wc-plugin/settings-two")
def test_two_wikis(tmp_path):
    """An array and the joined string Claude Code stores give the same."""
    wikis = [posix(tmp_path / "shop docs"), posix(tmp_path / "till-wiki")]
    repos = ["example/shop", "example/till"]
    setup = setup_of({"wikis": wikis, "repos": repos})
    assert (setup.wikis, setup.repos, setup.again) == (tuple(wikis), tuple(repos), "run /plugin configure")
    assert setup_of({"wikis": ",".join(wikis), "repos": ",".join(repos)}) == setup


@pytest.mark.checks("wc-plugin/settings-one")
def test_one_wiki(tmp_path):
    setup = setup_of({"wikis": posix(tmp_path / "team-wiki"), "repos": "example/shop"})
    assert (setup.wikis, setup.repos) == ((posix(tmp_path / "team-wiki"),), ("example/shop",))


@pytest.mark.checks("wc-plugin/settings-none")
def test_nothing_set(tmp_path):
    """Empty values: the server starts and says how to fill the settings in."""
    r = call_main(wiki_context.main, served_words({}), cwd=tmp_path, env=home_env(tmp_path),
                  input=messages(("wiki_info", {})))
    ((text, bad),) = texts(r)
    assert bad and text.endswith("; run /plugin configure")


@pytest.mark.boundary("wc-plugin/boundary-serve", "the manifest's command line over real pipes")
def test_boundary_serve(wiki_copy, sizes, shop, tmp_path, run):  # noqa: F811
    """Two wikis from a repository in repos; stdout is JSON lines only."""
    options = {"python": sys.executable, "wikis": [posix(wiki_copy.path), posix(sizes)], "repos": "example/shop"}
    words, env = started(options)
    assert words[0] == sys.executable and os.path.samefile(words[5], ENTRY)
    sent = messages(("search_wiki", {"query": "rounding"}))
    if boundary_run():
        r = run(words, cwd=shop, env={**home_env(tmp_path), **env}, input=sent)
    else:
        r = call_main(wiki_context.main, words[6:], cwd=shop, env=home_env(tmp_path), input=sent)
    ((text, bad),) = texts(r)
    first, second = text.split("\n\n")
    assert not bad and BILLING in first and second.startswith('[wiki-context: team wiki "sizes-wiki" at ')


@pytest.mark.checks("wc-plugin/settings-declared")
def test_settings_declared():
    """Every setting the server is given is declared, and each declared one is used."""
    declared = manifest()["userConfig"]
    server = json.dumps(manifest()["mcpServers"])
    assert set(re.findall(r"\$\{user_config\.(\w+)\}", server)) == set(declared)
    assert all(setting["title"] and setting["description"] for setting in declared.values())
    assert {setting["type"] for setting in declared.values()} == {"string"}
    lists = {name for name, setting in declared.items()
             if setting.get("multiple") is True and setting.get("required") is True}
    assert lists == {"wikis", "repos"}


@pytest.mark.checks("wc-plugin/copilot-manifest")
def test_copilot_manifest():
    """Copilot CLI doesn't fill in `${user_config...}`, and a plugin's server
    overrides the user's own registration of the same name. It reads
    .plugin/plugin.json first, and an empty mcpServers there hides the other
    manifest's server; without the field it would fall through to it."""
    copilot, claude = manifest(".plugin"), manifest()
    assert copilot.pop("mcpServers") == {}
    assert copilot == {key: value for key, value in claude.items() if key not in ("userConfig", "mcpServers")}


@pytest.mark.checks("wc-plugin/researcher-tools")
def test_researcher_tools():
    """The server's tools, in the plugin's, the user's own registration's and
    Copilot's spelling, and no other tool."""
    head = (PLUGIN / "agents/wiki-researcher.md").read_text(encoding="utf-8").split("\n---\n")[0]
    (tools,) = [line.partition(":")[2] for line in head.split("\n") if line.startswith("tools:")]
    prefixes = ("mcp__plugin_wiki-context-mcp_wiki-context__", "mcp__wiki-context__", "wiki-context/")
    assert [t.strip() for t in tools.split(",")] == [prefix + tool.name for prefix in prefixes
                                                     for tool in wc_tools.TOOLS]
