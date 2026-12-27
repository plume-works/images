---
display_name: plume-works workspace
description: Requires sysbox on the Docker host (no privileged fallback). Clones one repository; runs OpenCode and Claude remote control.
icon: /icon/docker.svg
---

# plume-works workspace

**The Docker host must have [sysbox](https://github.com/nestybox/sysbox) installed.** The workspace container runs
under the `sysbox-runc` runtime with systemd as PID 1; there is no privileged fallback, and without sysbox every
workspace fails to start.

One container per workspace, from `ghcr.io/plume-works/coder-template` pinned by digest, with the repository you
name cloned into `/home/dev/<repository>`, at the branch you name or else its default branch. Source and documentation:
[plume-works/images](https://github.com/plume-works/images), `templates/coder/`, image in `images/coder-template/`.

## What you get

- VS Code Desktop, VS Code in the browser (code-server, version pinned), a web terminal and SSH.
- **OpenCode**: its web UI, opened by the OpenCode button, for you only. It needs a wildcard access URL on the
  Coder deployment.
- **Claude remote control** in worktree mode on your repository: each remote session gets its own worktree.
- **A repository kept up to date**: at each start and every 10 minutes, the branch checked out in
  `/home/dev/<repository>` is pulled, then the tools it asks for are installed, and its Claude plugins installed and
  updated (as far as the choices below allow). The pull is fast-forward only, so your own commits, uncommitted changes
  and ignored files are never merged, rebased or overwritten.
- **The repository's own setup**: with **Trust workspace** on, its start hook, the mise task `pluwe-image-on-start`,
  runs as `dev` (who can use `sudo`) at each start, after its tools are installed and before the agent services start,
  with your Coder secrets in its environment. The agent services wait until it ends. If it fails, they start anyway and the startup script's log says
  so. It does not run again when a pull changes it: run `mise run pluwe-image-on-start` yourself, or restart.
  Define it in the repository's `mise.toml`, or as a script in any language: an executable file
  `mise-tasks/pluwe-image-on-start`.
- A Docker engine of your own inside the workspace.
- Git commits under the full name (or, if it has none, the username) and email of your Coder account.

Both agent services are supervised by systemd and restarted whenever they stop. Each runs in its own tmux
server, named after it: `tmux -L opencode attach -r` (or `-L claude-remote-control`) shows its screen, read-only;
without `-r` you can answer a prompt it waits on. The journal holds only each app's last screen when it exited:
`journalctl --user -u opencode -u claude-remote-control`, and `journalctl -u coder-agent` for the agent.

## Coder secrets

Every Coder secret you define reaches your terminals and both agent services; a new or changed secret takes effect
when you restart the workspace. Useful ones:

- `GITHUB_TOKEN`: `git clone`, `git push` and `gh` use it with no setup. Needed to clone a private repository.
- `OPENCODE_PASSWORD`: the password OpenCode's web UI asks for (user `opencode`), on top of your Coder sign-in.
  Without it, OpenCode makes up a new one at every start; find it with
  `tmux -L opencode capture-pane -p -S - | grep password`.
- Claude remote control needs a claude.ai subscription sign-in to function. Neither `ANTHROPIC_API_KEY`, `ANTHROPIC_AUTH_TOKEN` nor `CLAUDE_CODE_OAUTH_TOKEN` will allow remote control to be enabled. This Claude Code's limitation by design.

## Claude pre-approval

Two workspace-wide choices when you create the workspace, both on by default and fixed for its life: the
workspace is the sandbox. Switch them off only for really untrusted code; then Claude asks you as usual. Off only
means not granted: nothing already granted is revoked. Claude's onboarding welcome is skipped either way.

- **Claude remote control**: grants remote control's one-time consent, so it never waits on that prompt.
- **Trust workspace**: trusts the cloned repository, so remote control and Claude sessions start in it
  without a prompt, and approves the project MCP servers of every project in the workspace. It also trusts the
  repository in mise and installs the tools its `mise.toml` lists, at each start before the agent services start, and
  as it changes, and runs its start hook at each start; with it off, run `mise install` and
  `mise run pluwe-image-on-start` in the repository yourself.

Remote control sessions run in Claude's auto permission mode.

## Claude plugins from the repository

**Auto-install enabled Claude plugins from repo**, on by default and changeable at any restart: at each start,
every Claude plugin the repository's `.claude/settings.json` enables is installed for you, with the marketplaces
it declares, so remote control sessions have them too. It is offered only with **Trust workspace** on;
with trust off, nothing is installed. Off installs nothing new and removes nothing.

## First-time setup

Run `claude` in the repository and `/login` with your claude.ai subscription (accept the trust prompt if you
switched **Trust workspace** off). Remote control starts on its own within 15 seconds. You do this once:
sign-ins live in your home directory.

## What survives

Your home directory (the checkout, agent sign-ins, shell history) persists for the life of the workspace.
Everything else comes fresh from the image at every start, the Docker engine's images, containers, volumes and
build cache included ([why](https://github.com/plume-works/images/blob/main/docs/adr/0014-no-engine-storage-volumes.md)).
The repository is cloned only if `/home/dev/<repository>` has no checkout yet; the URL and branch cannot be changed later.
If the clone fails (a private repository without `GITHUB_TOKEN`, say), the workspace still starts and the startup
script's log says why; clone it into `/home/dev/<repository>` from a terminal and the agent services pick it up.
