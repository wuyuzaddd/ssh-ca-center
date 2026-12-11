# Domain Docs

How the engineering skills should consume this repo's domain documentation.

## Before exploring, read these

- `GLOSSARY.md` at the repo root.
- `docs/adr/` for decisions that touch the area you are working in.

This is a **single-context** repository. There is no `GLOSSARY-MAP.md` and no per-context glossary.

## File structure

```text
/
├── GLOSSARY.md
├── docs/
│   ├── adr/
│   ├── architecture.md
│   ├── data-dictionary.md
│   ├── development-plan.md
│   └── review-fix-prompts.md
├── specs/
└── .scratch/
```

## Use the glossary's vocabulary

When output names a domain concept, use the term defined in `GLOSSARY.md` (Subject, Initiator, Approver, TransportHop, LocalGrant, BreakGlass Certificate, etc.). Do not drift to avoided synonyms.

If a concept is missing from the glossary, either it is invented language (reconsider) or a real gap (note it for `/domain-modeling`).

## Architectural decisions

- Architecture decisions currently live in `docs/architecture.md` §0 and in the specs.
- ADRs go in `docs/adr/` when a decision is hard to reverse, surprising without context, and the result of a real trade-off.
- If an output contradicts an existing ADR, surface it explicitly rather than silently overriding it.

## Source-of-truth order

1. `api/openapi.yaml` + `schemas/` (wire contract)
2. `specs/` (behavioral spec)
3. `docs/architecture.md` + `docs/data-dictionary.md` (design and field semantics)
4. `GLOSSARY.md` (language)
5. `TODO.md` (follow-ups)
