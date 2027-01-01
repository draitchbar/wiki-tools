# 30. A command is a model, a controller and, for a report, a view
**Decision.** A script command keeps its model and its controller apart. The model takes typed values and returns values; it knows no `argv`, printing or exit code. The controller (`main`, or an `op_*` function per subcommand) parses `argv`, calls the model and writes the result. A command that presents a report adds a view: a pure function from the model's data to text. One-line results and refusals need none. An expected outcome is a return value; an exception means the function couldn't do its job. Allowed: catching an OS or parser error where it occurs, one `Die` raised up to `main`, and a broad catch at an outer edge (the guard fails closed). No CLI framework: each `main` parses by hand, and `wiki.py` dispatches.

**Why.** A model that prints can't be reused, or tested without reading stderr. `argparse` would change usage text, exit codes and option abbreviation, which callers and the guard's call-form grammar rely on.

**Consequences.**
- A split-off `model.py` or `*_model.py`, and the same for views, is in the command's folder and pure (16).
- The scripts share `sourcelib.run_main`, one `Die` and `contract.plugin_arg`; `sync_status` and `save` keep their own `main`.
- Messages and exit codes are an interface: a split leaves them as they are.
- Reconsider a framework at the first command with several combinable options.
