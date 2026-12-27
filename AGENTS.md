# Images repo

`README.md` states the repo purpose. Keep it current as the repo evolves, and brief: durable knowledge belongs in ADRs and `GLOSSARY.md`, not the README.

## Design principles

YAGNI, KISS, DRY.

YAGNI, KISS, DRY.

YAGNI, KISS, DRY.

## Code comments

A comment says why: a constraint, gotcha or rejected alternative the code cannot show. Never restate what the code, a step name or another comment already says. No file headers narrating the file.

## Scripts

Write scripts in Python 3 with the standard library only: the images' Python has no other packages. Shell stays for one-line commands in Dockerfiles, units and the Coder template.

Handle bad input without crashing: print an error naming what could not be done, carry on with the rest, and exit non-zero.

## Tests

Write tests in Python with pytest; they may use the packages of the `test` dependency group. Image tests and template tests are Gherkin features ([ADR 0027](docs/adr/0027-image-tests-are-gherkin-features.md)): a scenario states a promise in `GLOSSARY.md` terms, its steps hold the commands, and it passes on its own and in any order, which no run checks. Scenarios that only observe may share a container or workspace; one that changes what another could see gets its own.

The feature's text is what is checked:

- A number, name or version in a step is parsed from it and used in the assertion. A test rejects digits in a step's fixed text; names and spelled-out numbers are left to review.
- A Given states every precondition its Then relies on, and creates it or asserts it holds.
- A title claims no more than its steps check.

## Local temporary files

Use gitignored .tmp in the repo root for your temporary files, so you can clean them up once done.

## Credentials in tests

Delete a copied credential, and whatever holds it, as soon as the check finishes: a copied OAuth sign-in can renew and invalidate the original.

## Agent skills

### Issue tracker

Issues are tracked in GitHub Issues on `plume-works/images`, through the `gh` CLI. See `docs/agents/issue-tracker.md`.

### Triage labels

Uses the five default triage labels: `needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: one `GLOSSARY.md` at the repo root and ADRs in `docs/adr/`. Record decisions and glossary terms with the `domain-modeling` skill.
ADR is a Architecture DECISION RECORD, DO NOT PUT CODE IMPLEMENTATION DETAILS INTO IT EVER.

Delete superseded ADRs in the same PR that introduces replacement. List old decision under "Considered options".

@docs/agents/domain.md

## Shared decisions

Before a design, tooling, or configuration decision, run
`/agentdev-iwe:shared-knowledge-base`. It reads the decisions that several repositories share. An
accepted shared decision takes precedence over a decision of this repository, unless this
repository records an explicit exception.

## Reviews

Log every finding a reviewer dismissed, and end the task with a report of them for a human to review.

## Branches

NEVER commit on a harness-generated branch (`worktree-*` or `claude/*`). Before the first edit, create a work branch with `/agentdev:git-new-branch`, named from the user's request by that skill's "Choose the Name" rules.

## PR

NEVER PUT DIFFS into PR body, description, comments.
NEVER LIST FILES into PR body, description, comments.
