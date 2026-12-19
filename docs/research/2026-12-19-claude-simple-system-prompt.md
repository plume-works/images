# What `CLAUDE_CODE_SIMPLE_SYSTEM_PROMPT` changes in Claude's prompt

Research done 19 December 2026. Findings are as of Claude Code 2.1.346 on Opus 5.5 (`claude-opus-5-5`), in print
mode (`claude -p`). Interactive sessions were not captured.

## Initial problem

The Claude default settings in the Coder template image, and this repository's own `.claude/settings.json`, set
`CLAUDE_CODE_SIMPLE_SYSTEM_PROMPT=1`. The question was what prompt that setting gives, and what the prompt is
without it.

The Claude Code documentation describes the variable as a choice between the full system prompt and a shorter one
with abbreviated tool descriptions:

- **Unset:** Haiku 4.5, Sonnet 5, Opus 4.7 and earlier models in those families get the full prompt. Newer models
  get the shorter one.
- **`1`:** the shorter prompt on any model.
- **`0`, `false`, `no` or `off`:** the full prompt on any model, even where an experiment or server configuration
  would otherwise pick the shorter one.
- **Either prompt** keeps the full tool set, hooks, MCP servers and CLAUDE.md discovery.

## Methodology

1. Searched the `claude` binary for the variable. Its name appears only in a table of compiled identifiers, so the
   prompt text could not be tied to it by reading the binary.
2. Pointed `claude -p` at a local HTTP server that recorded each Messages API request and answered with an error.
   It used a throwaway `HOME` and a dummy API key, so no real credential was copied or sent.
3. Captured the request three times: with the variable unset, set to `1`, and set to `0`. Compared the `system`
   blocks and tool descriptions of the first request in each run.
4. Captured once more with `--bare` for comparison, since it is the other switch that shortens the prompt.

The variable must be removed from the environment for the "unset" run: a session started in a workspace with these
settings inherits `CLAUDE_CODE_SIMPLE_SYSTEM_PROMPT=1`, and a first attempt measured that by mistake.

## Findings

### Unset and `1` are the same on Opus 5.5

| Setting | System prompt | Tool descriptions | Tools |
|---|---|---|---|
| unset | 7,237 chars | 18,168 chars | 12 |
| `1` | 7,237 chars, identical to unset | 18,168 chars, identical to unset | 12 |
| `0` | 28,641 chars | 33,779 chars | 12 |

Opus 5.5 is one of the newer models that default to the shorter prompt, so setting `1` changes nothing on it. The
setting only takes effect on the older models listed above, which would otherwise get the full prompt.

### The shorter prompt

After the identity line (`You are a Claude agent, built on Anthropic's Claude Agent SDK.` in print mode), it has:

- a one-line agent statement and the security-testing policy
- **Harness:** Markdown output, permission modes, system reminders and hooks, pasted content, preferring dedicated
  tools, `file:line` references
- rules on they/them pronouns, confirming irreversible or outward-facing actions, reporting outcomes faithfully,
  and keeping the user's details private
- **Session-specific guidance:** running `/skill` commands through the Skill tool
- **Memory:** a short description of the file-based memory, its frontmatter and the `MEMORY.md` index
- **Environment**, **Context management**, and the rule on building games

### The full prompt

The same identity line, then sections that the shorter prompt drops or condenses:

- **System:** output, permission prompts, prompt-injection warnings, hooks, context compression
- **Doing tasks:** software-engineering framing; short recommendations for exploratory questions; no extra features,
  abstractions, error handling or compatibility shims; almost no code comments; testing UI changes in a browser
- **Executing actions with care:** reversibility and blast radius, with example lists of risky actions, checking
  `git status` before discarding work, and checking staged files for secrets
- **Using your tools:** preferring dedicated tools and making independent calls in parallel
- **Tone and style** and **Text output:** no emojis, concise answers, a sentence before the first tool call, a one-
  or two-sentence summary at the end of a turn
- **Session-specific guidance:** adds guidance on fork subagents
- **auto memory:** about four times longer, with defined memory types, examples, what not to save, and checking a
  memory before acting on it
- the same Environment, Context management and games sections

### Tool descriptions

The same 12 tools load in both prompts. Five descriptions are abbreviated in the shorter prompt; the rest are
unchanged.

| Tool | Shorter | Full |
|---|---|---|
| Bash | 2,119 | 10,669 |
| Agent | 3,225 | 8,225 |
| Read | 911 | 1,860 |
| Edit | 360 | 1,094 |
| Write | 240 | 618 |

### `--bare` is a different switch

`--bare` sets `CLAUDE_CODE_SIMPLE`, not `CLAUDE_CODE_SIMPLE_SYSTEM_PROMPT`. Its whole system prompt is the identity
line followed by the working directory and the date. Only Bash, Edit and Read load, and hooks, plugins, memory and
CLAUDE.md discovery are off.

## Open questions

- Whether interactive sessions follow the same defaults. Only print mode was captured.
- Whether this repository wants `1` at all. It is redundant on current models and shortens the prompt only on the
  older ones; `0` would be the setting that changes behaviour on current models.
