# Coder template image

`ghcr.io/plume-works/coder-template`: the core systemd image plus the Coder agent and two agent services
(OpenCode's server and Claude remote control), run directly as the workspace container by the **Coder template**
in [`templates/coder/`](../../templates/coder/). It is used only through that
template.

What a workspace gives its users, the Coder secrets they set and their first-time setup are in the
[template's README](../../templates/coder/README.md), which Coder shows on the template's page.
This page is for the administrator of the Coder host.

## Requirements on the Coder deployment

- **[sysbox](https://github.com/nestybox/sysbox) on the Docker host.** There is no privileged fallback: without
  sysbox, every workspace fails to start ([ADR 0001](../adr/0001-docker-engine-under-systemd.md)).
- A Linux Docker host reachable by the provisioner (`docker_socket` template variable, empty for the default).
- A **wildcard access URL** (`CODER_WILDCARD_ACCESS_URL`) for the OpenCode button: OpenCode's web UI cannot run
  under a path prefix, so without wildcards the button does not open.

## Pushing the template

`.github/workflows/coder-template.yml` pushes `templates/coder/` as template `plume-works` to both of the
maintainer's Coder servers whenever it changes on `main`, and on a manual run from `main`
([ADR 0025](../adr/0025-template-deployed-from-main.md)). Each push adds a version named after its commit and makes it
active; a server that fails does not hold back the other, and re-running its job retries it. Its name and description
come from the front matter of the template's README.

The servers are reachable only over the maintainer's tailnet. What the workflow needs, outside this repository:

- **Tailscale:** a federated identity (workload identity) for this repository's GitHub Actions, allowed tag
  `tag:ci`, whose client ID and audience are the repository variables `TS_OAUTH_CLIENT_ID` and `TS_AUDIENCE`. The
  tailnet policy lets `tag:ci` reach the servers on port 443, through the subnet route they sit behind, and resolves
  their names with split DNS.
- **GitHub:** one environment per server, `coder-amd64` and `coder-arm64`, each limited to the `main` branch, with
  secret `CODER_SESSION_TOKEN`: a token of a template administrator on that server (`coder tokens create`). Renew it
  before it expires; an expired token fails only that server's job.

To push by hand, for example under a scratch name for the manual check, install the
[Coder CLI](https://coder.com/docs/install/cli/) and, from a clean checkout:

```sh
coder login https://coder.example.com
coder templates push <name> -d templates/coder -m "<commit or change>" -y
```

`main.tf` pins the image by digest, and Renovate's "plume-works images" pull request moves it as soon as
`edge` moves, merging itself once its checks pass.

## Troubleshooting

- Each agent service runs its app in its own tmux server, named after its unit
  ([ADR 0015](../adr/0015-agent-services-run-inside-tmux.md)). As the workspace user, `ls /tmp/tmux-$(id -u)`
  lists the tmux sockets, among them one per running agent service. To see where one is stuck:
  `tmux -L opencode attach -r` or `tmux -L claude-remote-control attach -r` (read-only, so a stray keystroke cannot
  reach the app; detach with `Ctrl-b d`). Attach without `-r` to answer a prompt the app waits on.
- Logs: `journalctl -u coder-agent` and `journalctl --user -u opencode -u claude-remote-control`. The journal holds
  none of an app's live output, only its last screen (with scrollback) each time it exited.
- A new or rotated Coder secret reaches the services only on workspace restart
  ([ADR 0002](../adr/0002-coder-secrets-reach-services-through-systemd.md)).
- Claude remote control never sees `ANTHROPIC_API_KEY`, `ANTHROPIC_AUTH_TOKEN` or `CLAUDE_CODE_OAUTH_TOKEN`, and
  keeps retrying until the user has `/login`ed and the repository is trusted: by Claude pre-approval unless
  switched off at creation, else by running `claude` in it
  ([ADR 0017](../adr/0017-anthropic-tokens-kept-from-remote-control.md),
  [ADR 0016](../adr/0016-claude-pre-approval-on-by-default.md)).
- A Claude plugin the repository enables but that is missing: `journalctl --user -u claude-repo-plugins` says
  which marketplace or plugin could not be installed at the last start (a private marketplace needs a
  `GITHUB_TOKEN` Coder secret).
- The Claude pre-approval choices are workspace-wide, because the workspace is the sandbox: only trust names the
  cloned repository; every project's MCP servers in the workspace are approved ([ADR 0016](../adr/0016-claude-pre-approval-on-by-default.md)).
- Claude default settings (`images/coder-template/claude/claude-default-settings.json`) are written over
  `~/.claude/settings.json` at every workspace start, so a change made there lasts only until the next start;
  `~/.claude.json` and project settings are untouched.
- One volume per workspace persists across rebuilds: `/home/dev`. Everything else is recreated at every start,
  the Docker engine's storage included ([ADR 0014](../adr/0014-no-engine-storage-volumes.md)).
