# Project understanding

CineOps Guard is a production-safety gate for film shoots. Its core promise is that no stunt or
hazard scene is approved unless it passes a deterministic check against written safety rules, and
that a human override is always attributed and explained. Script intake, storyboards, reference
audio, rehearsal and dailies review sit around that gate.

Sources: all Python and TypeScript in the repository, `docs/PRD.md`, `docs/TRD.md`,
`docs/UI_UX_BRIEF.md`, the deploy workflow, and a run of the original code against a scratch database.

## Users (from the PRD)

| Role | Main job |
|---|---|
| Safety lead | Run checks, record overrides |
| 1st AD | Keep the schedule and safety confirmations current |
| Director | Storyboards, dailies |
| Sound | Reference music and dialogue reads |
| Actor | Rehearse |
| Admin | Users, safety rules |

## Rules the product must not break

1. The compliance decision is code, not a model's opinion.
2. An unknown safety fact counts as "not confirmed", never as "fine".
3. The audit trail is append-only.
4. An override needs a named person and a reason.

The original code broke all four; see `TECHNICAL_DEBT.md`.

## Main workflow

Create production -> upload script PDF -> review extracted scenes -> confirm safety facts ->
run checks -> fix or override -> shoot -> upload dailies -> review flags.
