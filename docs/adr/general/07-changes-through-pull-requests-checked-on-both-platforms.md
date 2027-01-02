# 7. Changes through pull requests, checked on both platforms
**Decision.** `main` changes only through pull requests. CI (`ci.yml`) runs lint (`bash scripts/dev-lint.sh`: ruff, mypy, shellcheck, no CRLF) and the suite, plain and with `--e2e`, on Linux and Windows; Claude reviews each pull request and, when scripts change, proposes refactorings (`claude-review.yml`; 14 and 29).

**Why.** Every script must run under Linux bash and Git Bash on Windows, and most Windows problems only show on Windows.

**Consequences.** Lint must also be clean before committing, through the same script. Line endings are LF everywhere (`.gitattributes`). Real use in a wiki is still checked by hand for changes that affect sessions.
