# Ontology

The data model of this wiki: a made-up example. A change adds 1 to `version` and gets a `schema` entry in `wiki/log.md`.

```json
{
  "format": 1,
  "version": 3,
  "fields": {
    "role": {"kind": "text"},
    "status": {"kind": "enum", "values": ["open", "decided", "dropped"], "replaced_values": {"pending": "open"}},
    "status_as_of": {"kind": "date"},
    "decided_on": {"kind": "date"},
    "valid_until": {"kind": "date"},
    "held_on": {"kind": "date"}
  },
  "relations": {
    "supersedes": {"def": "This page replaces the target as current.", "to": "same", "inverse": "superseded_by"},
    "offered_by": {"def": "The organisation that made the offer.", "to": ["organisation"], "inverse": "offers"},
    "decided_by": {"def": "Who took the decision.", "to": ["person"], "inverse": "decided"},
    "about": {"def": "The offer or topic discussed.", "to": ["offer", "topic"], "inverse": "discussed_in"},
    "works_for": {"def": "Employer or principal.", "to": ["organisation"], "inverse": "staff"}
  },
  "types": {
    "person": {"def": "A named individual the project deals with.", "folder": "people", "required": ["role"], "optional": ["works_for"]},
    "organisation": {"def": "A company or authority: supplier, bank, municipality.", "folder": "organisations", "required": [], "optional": []},
    "offer": {"def": "One version of a priced proposal from one organisation.", "folder": "offers", "required": ["offered_by", "status", "status_as_of"], "optional": ["valid_until", "supersedes"]},
    "decision": {"def": "A choice made or pending, by whom and when.", "folder": "decisions", "required": ["status", "status_as_of"], "optional": ["decided_on", "decided_by", "about", "supersedes"]},
    "meeting": {"def": "A dated meeting or call and what it settled.", "folder": "meetings", "required": ["held_on"], "optional": ["about"]},
    "topic": {"def": "A subject area that gathers pages: heating, financing.", "folder": "topics", "required": [], "optional": []}
  },
  "deprecated": {
    "meeting_note": {"kind": "type", "replaced_by": "meeting", "since": 3, "reason": "one type for meetings and calls"},
    "date": {"kind": "field", "replaced_by": "held_on", "since": 3, "reason": "one date field per meaning"}
  },
  "cqs": [
    {"id": "open-decisions", "q": "Which decisions are still open, and since when?", "query": {"type": "decision", "where": {"status": "open"}}},
    {"id": "current-offers", "q": "Which offers are current, and which version did each replace?", "query": {"type": "offer", "where": {"status": "open"}}},
    {"id": "supplier-offers", "q": "Which offers has a given supplier made?", "query": {"type": "offer", "has": ["offered_by"]}},
    {"id": "who-decided", "q": "Who decided what, and on which offer?", "query": {"type": "decision", "has": ["decided_by"]}},
    {"id": "why-chosen", "q": "Why did we pick one supplier over another?"}
  ]
}
```
