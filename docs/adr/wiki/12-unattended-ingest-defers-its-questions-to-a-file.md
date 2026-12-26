# 12. Unattended ingest defers its questions to a file
**Decision.** `/wiki:ingest <key|all> --unattended` never asks and never guesses. What it would ask becomes a question in the wiki's `open-questions.md`, and each page it concerns gets a marker with its ID. The user answers or dismisses the questions with `/wiki:clarify`, started only by the user.

**Why.** A scheduled ingest is only useful if it can't stall on a question and can't write a guess into the wiki. One file, with markers where the facts belong, keeps what is missing visible and brings the answers back through the user.

**Consequences.**
- A run starts only when the files it writes have no uncommitted changes. It refuses a source's first ingest and a source that must be checked again (**Check needed**). Where a contract asks the user, it takes the choice that fetches and writes nothing extra.
- Material with instructions in it is held back whole. Its question has no marker, and only `/wiki:clarify` closes it.
- A later ingest closes an unclear fact or a conflict its material settles. None applies an answer typed into the file.
- Every run that reads a tool-neutral source (10), attended or not, first selects a reader the session has (11) and tests it with one call, before anything changes. With no reader the source is skipped and reported.
- Details: `docs/dev/skills-design.md`, "Unattended ingest".
