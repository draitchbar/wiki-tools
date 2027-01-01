# 34. Folders by feature over a guard and a shared folder
**Decision.** The `wiki` plugin's Python is one package, `wikiplugin/` in `plugins/wiki/scripts/`. Its folders are features, above a shared folder, above the guard's. A folder imports only itself and lower ones, in one form (`from wikiplugin.<folder> import <module>`). What the guard loads goes in `guard/`; what serves one feature, in that feature's folder, a new command that fits none in a new one; what several use and none owns, in `shared/`. Directly in `scripts/` is only what something outside starts by path or imports by name.

**Why.** Forty-nine modules side by side didn't show which belong together or what the guard depends on. Folders by feature keep what changes together in one place; folders by layer spread each feature over two. One package, because a wiki's own wrapper runs with `scripts/` on its import path: a module of its own named `shared.py` would silently get the plugin's.

**Consequences.**
- `FOLDERS` in `tests/test_structure.py` is the order, and the test checks it.
- The order of modules inside a folder is free, without import cycles.
- A name doesn't repeat its folder's; the importing file writes `<folder>_<module>`.
- A module can't be started as a file, only through `wiki.py` (4).
- A change across files reaches a cloud clone while its start hooks run (19): rebuild the snapshots after a large move.
