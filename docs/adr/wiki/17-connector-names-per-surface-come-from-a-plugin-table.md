# 17. Connector names per surface come from a plugin table
**Decision.** A claude.ai connector's tools have other names in a cloud session than locally. The plugin's table, `sources/connectors.md`, pairs each connector's local server name with its cloud names. A binding is made locally, in local names. With cloud sessions on for the wiki (25), `{wiki} sources settings` gives its rules under the cloud names too, for the committed settings. Names match exactly; the table maps local to cloud, never back.

**Why.** Settings rules are literal: under the other names nothing denied the write tools, while routines run in auto mode. A cloud session reads only the committed settings, and a deny beats an allow. Rejected: a binding per environment (the same mapping in every instance); settings generated in the cloud (not read there); a guard that maps names (a second layer over rules that can say it).

**Consequences.**
- With cloud sessions off, only the guard denies cloud names (25).
- A tool bound only with a limit is always denied under its cloud names, by a settings rule: the guard checks limits under the bound name only.
- An unreadable table fails closed. In the cloud, a source without its cloud-name rules stops.
- Accepted: while a source file is broken, a bound read tool passes under its cloud name.
- Details, other rejected routes: `sources/connectors.md`; `docs/sources.md`, "Cloud names".
