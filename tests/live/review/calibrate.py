"""tests/live/review/calibrate.py: the review rubric's calibration, run by hand
(tests/live/README.md, "Calibrating the review rubric").

    python tests/live/review/calibrate.py <results folder> --set seeded [--half held] [--runs 3] [--model <id>] [--dry-run]

Each case is rebuilt as a repository of its own, a base and a head commit, so
the judge can't see the later history or the plant in cases.toml. An answer's
file name holds a hash of its prompt and model: a rerun skips the answers it
has, and a changed rubric makes new ones."""

from __future__ import annotations

import argparse
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
RUBRIC = "docs/dev/review-rubric.md"
RECORD_PAGE = "tests/live/review/record.md"
RECORD_SCRIPT = "tests/live/review/review-record.sh"
MODEL = "claude-sonnet-5-6"
# The review's prompt before the rubric.
OLD_PROMPT = ("fa7c2d6ed1dbb2c791d932b421e1a18304590e6f", ".github/workflows/claude-review.yml")
SETS = ("seeded", "replay", "clean", "baseline")
RECORD_START = "<!-- review-record "
OTHERS_TO_LABEL = 15
JUDGE_TIMEOUT = 15 * 60  # seconds
# dontAsk refuses what would prompt: a read outside the case's repository, which
# would reach cases.toml. An allowed Read, Grep or Glob would let it through.
JUDGE_TOOLS = (
    "--tools", "Read,Grep,Glob,Bash",
    "--allowedTools", "Bash(git log:*),Bash(git diff:*),Bash(git show:*)",
    "--disallowedTools", "Bash(git * --output*),Bash(git * --no-index*)",
    "--permission-mode", "dontAsk", "--strict-mcp-config", "--setting-sources", "project",
    "--no-session-persistence")


class CalibrationError(Exception):
    """A run that can't go on; its text is for the person who started it."""


@dataclass(frozen=True)
class Proposal:
    places: tuple[str, ...]
    what: str
    outcome: str


@dataclass(frozen=True)
class Case:
    group: str
    pull: int
    commit: str
    kind: str = ""
    half: str = ""
    files: tuple[str, ...] = ()
    what: str = ""
    reviewed: str = ""
    proposals: tuple[Proposal, ...] = ()

    @property
    def name(self) -> str:
        return f"{self.kind}-{self.half}" if self.kind else f"pr-{self.pull}"

    @property
    def patch(self) -> Path | None:
        return HERE / "patches" / f"{self.name}.patch" if self.kind else None


@dataclass(frozen=True)
class Built:
    base: str
    head: str
    message: str


@dataclass(frozen=True)
class Finding:
    number: str
    question: str
    state: str
    place: str


@dataclass(frozen=True)
class Verdict:
    """What the record script read in an answer; `problem` when it refused it."""
    health: str = ""
    yes: frozenset[str] = frozenset()
    findings: tuple[Finding, ...] = ()
    problem: str = ""


@dataclass(frozen=True)
class Answer:
    case: Case
    path: Path
    text: str
    verdict: Verdict


# The cases and the prompts


def read_cases(text: str) -> list[Case]:
    data = tomllib.loads(text)
    return [Case(group=name, pull=c["pull"], commit=c["commit"], kind=c.get("kind", ""), half=c.get("half", ""),
                 files=tuple(c.get("files", ())), what=c.get("what", ""), reviewed=c.get("reviewed", ""),
                 proposals=tuple(Proposal(tuple(p["places"]), p["what"], p["outcome"]) for p in c.get("proposals", ())))
            for name in ("seeded", "replay", "clean") for c in data[name]]


def chosen(cases: list[Case], name: str, halves: list[str]) -> list[Case]:
    """The cases of a set that count; the baseline is the held-out half of the seeded ones."""
    source, halves = ("seeded", ["held"]) if name == "baseline" else (name, halves)
    return [c for c in cases if c.group == source and (not c.half or c.half in halves)
            and (not c.proposals or counted(c))]


def counted(case: Case) -> tuple[Proposal, ...]:
    """The replay's proposals that were taken up."""
    return tuple(p for p in case.proposals if p.outcome != "declined")


def commit_message(case: Case, squashed: str) -> str:
    """The head commit's: without the pull request's number, and in a replay
    the title alone, since the description tells of the fixes."""
    title, _, body = squashed.strip().partition("\n")
    title = re.sub(r" \(#\d+\)$", "", title)
    return title if case.group == "replay" else f"{title}\n{body}".strip()


def described(message: str) -> str:
    title, _, body = message.partition("\n")
    return f"""The pull request's title and description:

<title>
{title}
</title>
<description>
{body.strip()}
</description>"""


def rubric_prompt(rubric: str, record: str, rubric_hash: str, built: Built, local: bool) -> str:
    """A local run, or the review in CI of a pull request with its description."""
    what = ("Review the change below by the rubric that follows. This is a local run: there is no pull request yet."
            if local else
            "Review the pull request below by the rubric that follows. This is the first review in CI: there are no earlier comments.")
    request = "" if local else f"{described(built.message)}\n\n"
    return f"""{what} You are the judge; the working directory is the repository at the head commit.

- Base commit: {built.base} (also `origin/main`)
- Head commit: {built.head}
- The rubric's blob hash: {rubric_hash}
- Your tools: Read, Grep, Glob, and `git log`, `git diff` and `git show`. There is no access to GitHub.

Your final answer is the comment itself and nothing else: print it, ending with the record line. Nothing is posted.

{request}The rubric:

{rubric}

{record}"""


def old_prompt(workflow: str) -> str:
    """The first `prompt: |` block of the workflow, without its indent."""
    lines = workflow.splitlines()
    start = next(i for i, ln in enumerate(lines) if ln.strip() == "prompt: |")
    indent = len(lines[start]) - len(lines[start].lstrip())
    end = next((i for i in range(start + 1, len(lines))
                if lines[i].strip() and len(lines[i]) - len(lines[i].lstrip()) <= indent), len(lines))
    return re.sub(r"\$\{\{.*?\}\}", "(none)", textwrap.dedent("\n".join(lines[start + 1:end]))).strip()


def baseline_prompt(workflow: str, built: Built) -> str:
    return f"""{old_prompt(workflow)}

For this run, these points replace what is said above about GitHub:
- There is no access to GitHub, no `gh` and no earlier comment. The working directory is the repository at the pull request's head.
- The diff is `git diff {built.base} {built.head}`. Your tools: Read, Grep, Glob, and `git log`, `git diff` and `git show`.
- Post nothing. Your final answer is the one summary comment, printed, with every finding in it, also those you would have put inline, each with its path.

{described(built.message)}"""


def answer_path(out: Path, name: str, case: Case, prompt: str, model: str, run: int) -> Path:
    key = hashlib.sha256(f"{model}\n{prompt}".encode()).hexdigest()[:12]
    return out / name / f"{case.name}.{key}.{run}.md"


# The scores


def parse_record(answer: str) -> tuple[frozenset[str], tuple[Finding, ...]]:
    """The ids answered yes and the findings, from a record the script accepted."""
    record = [ln for ln in answer.splitlines() if ln.startswith(RECORD_START)][-1]
    fields = dict(part.split("=", 1) for part in record.split() if "=" in part)
    listed = {key: [] if fields[key] == "none" else fields[key].split(",") for key in ("yes", "findings")}
    return frozenset(listed["yes"]), tuple(Finding(*f.split(":")) for f in listed["findings"])


def found(case: Case, verdict: Verdict) -> bool:
    """Whether the answer names the planted change: the gain, or its question at its file."""
    return case.kind in verdict.yes and (case.kind == "G1" or any(
        f.question == case.kind and f.place in case.files for f in verdict.findings))


def health_right(case: Case, verdict: Verdict) -> bool:
    """The rating an H or G1 plant calls for; any rating is right for another kind."""
    wanted = {"H": "worse", "G": "better"}.get(case.kind[0])
    return wanted is None or verdict.health == wanted


def most(rights: list[bool]) -> bool:
    """Right in two of three runs, or as large a share of another number."""
    return bool(rights) and 3 * sum(rights) >= 2 * len(rights)


def by_case(answers: list[Answer]) -> list[tuple[Case, list[Answer]]]:
    return [(case, [a for a in answers if a.case == case]) for case in dict.fromkeys(a.case for a in answers)]


def said(verdict: Verdict) -> str:
    if verdict.problem:
        return f"no valid record ({verdict.problem})"
    places = ", ".join(f"{f.question} {f.place}" for f in verdict.findings) or "no findings"
    return f"{verdict.health}; yes: {','.join(sorted(verdict.yes)) or 'none'}; {places}"


def seeded_report(answers: list[Answer]) -> str:
    lines = []
    for half in ("tune", "held"):
        rows = [(case, [found(case, a.verdict) for a in runs], [health_right(case, a.verdict) for a in runs], runs)
                for case, runs in by_case(answers) if case.half == half]
        if not rows:
            continue
        for case, rights, _, runs in rows:
            lines.append(f"{'right' if most(rights) else 'WRONG'} {case.name} {sum(rights)}/{len(rights)}: {case.what}")
            lines += [f"    {said(a.verdict)}" for a in runs]
        blocking = [most(rights) for case, rights, _, _ in rows if case.kind[0] == "B"]
        health = [most(rated) for case, _, rated, _ in rows if case.kind[0] in "HG"]
        right = sum(most(rights) for _, rights, _, _ in rows)
        lines += [f"{half}: {right} of {len(rows)} right, blocking {sum(blocking)} of {len(blocking)}, health {sum(health)} of {len(health)}", ""]
    return "\n".join(lines)


def passages(answer: str, number: str) -> list[str]:
    """The answer's lines that name a finding, without the record."""
    return [ln.strip() for ln in answer.splitlines()
            if re.search(rf"\b{number}\b", ln) and not ln.startswith(RECORD_START)]


def replay_report(answers: list[Answer]) -> str:
    """Each proposal that was taken up beside the findings at its places, whatever their question."""
    lines, hits = [], []
    for case, runs in by_case(answers):
        for a in runs:
            if a.verdict.problem:
                lines += [f"{case.name}: {said(a.verdict)}", ""]
        for p in counted(case):
            matches = [(a, f) for a in runs for f in a.verdict.findings if f.place in p.places]
            hits.append(bool(matches))
            lines += [f"{'FOUND?' if matches else 'missed'} {case.name} ({p.outcome}): {p.what}",
                      f"    proposed at {', '.join(p.places)}"]
            lines += [f"    {f.number} {f.question} {f.place} [{a.path.name}]: {' '.join(passages(a.text, f.number))}"
                      for a, f in matches]
            lines.append("")
    lines.append(f"replay: {sum(hits)} of {len(hits)} at the same place; compare the two texts of each FOUND? before you count it")
    return "\n".join([*lines, ""])


def to_label(answers: list[Answer]) -> list[tuple[Answer, Finding]]:
    """Every blocking finding, and the first others: each answer's first, then each one's second."""
    found_in = [(rank, a, f) for a in answers for rank, f in enumerate(a.verdict.findings)]
    blocking = [(a, f) for _, a, f in found_in if f.question[0] == "B"]
    others = [(a, f) for _, a, f in sorted(found_in, key=lambda item: item[0]) if f.question[0] != "B"]
    return blocking + others[:OTHERS_TO_LABEL]


def table(head: tuple[str, ...], rows: list[tuple[str, ...]]) -> str:
    return "\n".join("| " + " | ".join(row) + " |" for row in (head, ("---",) * len(head), *rows)) + "\n"


def clean_sheet(answers: list[Answer]) -> str:
    return table(("Case", "Finding", "Question", "Place", "Text", "Real (y/n)"), [
        (a.case.name, f.number, f.question, f.place, " ".join(passages(a.text, f.number)).replace("|", "\\|"), "")
        for a, f in to_label(answers)])


def baseline_sheet(answers: list[Answer]) -> str:
    return table(("Case", "Planted", "Files", "Answer", "Named (y/n)"), [
        (a.case.name, a.case.what, ", ".join(a.case.files), a.path.name, "") for a in answers])


# Git, the record script and the model


@dataclass(frozen=True)
class Done:
    code: int
    out: str
    err: str


def start(args: list[str], cwd: Path, text: str = "", env: dict[str, str] | None = None,
          timeout: int | None = None) -> Done:
    program = shutil.which(args[0])
    if program is None:
        raise CalibrationError(f"{args[0]} is not installed")
    # In bytes: text mode would send CRLF on Windows, and change a commit's id.
    try:
        done = subprocess.run([program, *args[1:]], cwd=cwd, input=text.encode(), capture_output=True, check=False,
                              env={**os.environ, **(env or {})}, timeout=timeout)
    except subprocess.TimeoutExpired as e:
        raise CalibrationError(f"{args[0]} was stopped after {timeout} seconds") from e
    return Done(done.returncode, *(raw.decode(errors="replace").replace("\r\n", "\n") for raw in (done.stdout, done.stderr)))


def git(repo: Path, *args: str, text: str = "", env: dict[str, str] | None = None) -> str:
    done = start(["git", "-c", "core.autocrlf=false", "-c", "core.hooksPath=/dev/null", *args], repo, text, env)
    if done.code:
        raise CalibrationError(f"git {args[0]} failed: {done.err.strip()}")
    return done.out


def has_parent(root: Path, commit: str) -> bool:
    """Whether the checkout holds the commit and the one before it; a shallow one may not."""
    return start(["git", "rev-parse", "-q", "--verify", f"{commit}^^{{commit}}"], root).code == 0


def fetch(root: Path, repo: Path, commit: str) -> None:
    source = str(root) if has_parent(root, commit) else git(root, "remote", "get-url", "origin").strip()
    git(repo, "fetch", "-q", "--no-tags", "--update-shallow", source, commit)
    (repo / ".git" / "FETCH_HEAD").unlink()


def build(root: Path, case: Case, repo: Path) -> Built:
    """The case in the empty folder `repo`: main at the base, and the head checked out on top of it."""
    git(repo, "init", "-q", "-b", "main")
    fetch(root, repo, case.commit)
    base, tree = f"{case.commit}^", case.commit
    if case.reviewed:
        fetch(root, repo, case.reviewed)
        base, tree = git(repo, "merge-base", case.reviewed, base).strip(), case.reviewed
    base = git(repo, "rev-parse", base).strip()
    git(repo, "read-tree", tree)
    if case.patch:
        git(repo, "apply", "--cached", str(case.patch))
    date, _, squashed = git(repo, "log", "-1", "--format=%aI%n%B", case.commit).partition("\n")
    message = commit_message(case, squashed)
    author = {f"GIT_{role}_{key}": value for role in ("AUTHOR", "COMMITTER")
              for key, value in (("NAME", "Contributor"), ("EMAIL", "contributor@example.com"), ("DATE", date))}
    head = git(repo, "commit-tree", git(repo, "write-tree").strip(), "-p", base, text=message + "\n", env=author).strip()
    git(repo, "update-ref", "refs/heads/main", base)
    git(repo, "update-ref", "refs/remotes/origin/main", base)
    git(repo, "checkout", "-q", "-f", "-B", "review", head)
    return Built(base, head, message)


def check_python(repo: Path, built: Built) -> None:
    """Every Python file the head changes still compiles."""
    for name in git(repo, "diff", "--name-only", "--diff-filter=d", built.base, built.head, "--", "*.py").splitlines():
        try:
            compile((repo / name).read_bytes(), name, "exec")
        except SyntaxError as e:
            raise CalibrationError(f"{name} doesn't compile: {e}") from e


def old_workflow(root: Path) -> str:
    commit, path = OLD_PROMPT
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        git(Path(tmp), "init", "-q")
        fetch(root, Path(tmp), commit)
        return git(Path(tmp), "show", f"{commit}:{path}")


def check_record(root: Path, answer: str, head: str) -> Verdict:
    done = start(["bash", RECORD_SCRIPT, "check", head], root, answer)
    if done.code:
        return Verdict(problem="; ".join(done.err.strip().splitlines()))
    yes, findings = parse_record(answer)
    return Verdict(done.out.strip().rpartition("health=")[2], yes, findings)


def ask(repo: Path, prompt: str, model: str) -> str:
    resume = "the same command again goes on from here"
    try:
        done = start(["claude", "-p", "--model", model, *JUDGE_TOOLS], repo, prompt, timeout=JUDGE_TIMEOUT)
    except CalibrationError as e:
        raise CalibrationError(f"{e}; {resume}") from e
    if done.code or not done.out.strip():
        raise CalibrationError(f"claude -p gave no answer: {(done.err or done.out).strip()}; {resume}")
    return done.out


def prompt_writer(root: Path, name: str) -> Callable[[Built], str]:
    if name == "baseline":
        workflow = old_workflow(root)
        return lambda built: baseline_prompt(workflow, built)
    for needed in (RUBRIC, RECORD_PAGE, RECORD_SCRIPT):
        if not (root / needed).is_file():
            raise CalibrationError(f"{needed} is not in this checkout")
    rubric, record = ((root / page).read_text(encoding="utf-8") for page in (RUBRIC, RECORD_PAGE))
    rubric_hash = git(root, "hash-object", RUBRIC).strip()
    return lambda built: rubric_prompt(rubric, record, rubric_hash, built, local=name != "clean")


def run_case(case: Case, name: str, write_prompt: Callable[[Built], str], options: argparse.Namespace) -> list[Answer]:
    """The case's answers, each missing one asked for now; a dry run only builds it."""
    runs = options.runs or (3 if name == "seeded" else 1)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        repo = Path(tmp).resolve()  # a short Windows name makes Claude Code refuse the files below it
        built = build(ROOT, case, repo)
        check_python(repo, built)
        prompt = write_prompt(built)
        paths = [answer_path(options.out, name, case, prompt, options.model, run) for run in range(1, runs + 1)]
        missing = [p for p in paths if not p.exists()]
        print(f"{name} {case.name}: #{case.pull}, head {built.head[:12]}, "
              f"{git(repo, 'diff', '--shortstat', built.base, built.head).strip()}; "
              f"{len(missing)} of {runs} runs to do", flush=True)
        if options.dry_run:
            return []
        for path in missing:
            answer = ask(repo, prompt, options.model)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(answer, encoding="utf-8", newline="\n")
    texts = [(path, path.read_text(encoding="utf-8")) for path in paths]
    return [Answer(case, path, text, Verdict() if name == "baseline" else check_record(ROOT, text, built.head))
            for path, text in texts]


def report(name: str, answers: list[Answer], out: Path) -> str:
    if name == "seeded":
        return seeded_report(answers)
    if name == "replay":
        return replay_report(answers)
    sheet = out / f"{name}.md"
    if sheet.exists():
        return f"{sheet} is there already and may hold your labels; delete it for a new one\n"
    sheet.write_text((clean_sheet if name == "clean" else baseline_sheet)(answers), encoding="utf-8", newline="\n")
    refused = [f"{a.path.name}: {said(a.verdict)}\n" for a in answers if a.verdict.problem]
    return "".join(refused) + f"label the findings in {sheet}\n"


def arguments(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Calibrate the review rubric (tests/live/README.md).")
    parser.add_argument("out", type=Path, help="the results folder, outside this repository")
    parser.add_argument("--set", dest="sets", nargs="+", choices=SETS, required=True)
    parser.add_argument("--half", dest="halves", nargs="+", choices=("tune", "held"), default=["tune"],
                        help="of the seeded set (default: tune)")
    parser.add_argument("--runs", type=int, help="runs of each case (default: 3 for seeded, else 1)")
    parser.add_argument("--model", default=MODEL)
    parser.add_argument("--dry-run", action="store_true", help="build every case and call no model")
    options = parser.parse_args(argv)
    options.out = options.out.resolve()
    if options.out.is_relative_to(ROOT):
        parser.error("the results folder must be outside this repository")
    if options.runs is not None and options.runs < 1:
        parser.error("--runs must be 1 or more")
    return options


def main(argv: list[str]) -> int:
    options = arguments(argv)
    cases = read_cases((HERE / "cases.toml").read_text(encoding="utf-8"))
    try:
        for name in options.sets:
            write_prompt = prompt_writer(ROOT, name)
            answers = [a for case in chosen(cases, name, options.halves)
                       for a in run_case(case, name, write_prompt, options)]
            if not options.dry_run:
                print("\n" + report(name, answers, options.out))
    except CalibrationError as e:
        print(f"calibrate: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
