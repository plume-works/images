# Images

Container images published by plume-works for running and developing software with coding agents.
See [GLOSSARY.md](GLOSSARY.md) for the vocabulary and [docs/adr/](docs/adr/) for the decisions behind them.

This repository publishes four images and nothing else. Each is built on the one before it, from the same
commit, so CI, workspaces and dev containers always have the same toolchain.

| Image | Who it is for | Usage |
|---|---|---|
| Core image `ghcr.io/plume-works/core` | CI authors | [docs/usage/core.md](docs/usage/core.md) |
| Core systemd image `ghcr.io/plume-works/core-systemd` | Builders of the two images below | [docs/usage/core-systemd.md](docs/usage/core-systemd.md) |
| Coder template image `ghcr.io/plume-works/coder-template` | Coder host administrators (and, through its template, workspace users) | [docs/usage/coder-template.md](docs/usage/coder-template.md) |
| Devcontainer base image `ghcr.io/plume-works/devcontainer-base` | Developers using a dev container from local VS Code | [docs/usage/devcontainer-base.md](docs/usage/devcontainer-base.md) |

All four are published for `linux/amd64` and `linux/arm64`. The tags are `edge` (the latest tested `main`;
it moves on all four images together, and only when every image passes on both architectures), `edge-<sha>` (the
images built from that `main` commit, kept forever) and `pr-N` (a pull request, deleted two weeks after it closes).
Untagged images are deleted ([ADR 0026](docs/adr/0026-every-edge-keeps-a-commit-tag.md)). There are no version tags:
pin by tag and digest, `<image>:edge@sha256:<digest>`, and let Renovate propose digest bumps. The `cache-amd64` and `cache-arm64` tags are CI's
build cache, not images to pull.

**Not a goal for now:** an image deployed as a service that takes coding requests from agents. It is a known
future image, but the four images above should not grow features in anticipation of it.

**What the core image carries:** only what the images themselves need, plus interactive conveniences at the
maintainer's discretion. A repository's toolchains belong in its own `mise.toml`
([ADR 0025](docs/adr/0025-repository-tools-come-from-its-mise-toml.md)).

## Developing this repository

This repository is developed inside its own devcontainer base image (`.devcontainer.json`, privileged-mode
snippet), so the image gets continuous real use and its engine builds and tests the images.

It takes no outside contributions: pull requests come from collaborators' branches of this repository, and forks
are not supported ([ADR 0020](docs/adr/0020-pull-requests-from-collaborators-only.md)).

Each image lives in `images/<name>/`, with its image tests in `tests/<name>/`; `images/docker-bake.hcl` lists them, and
`.github/workflows/images.yml` builds, tests and publishes them all.

### Building and testing

```sh
(cd images && docker buildx bake)
uv run pytest tests/core -n 2
uv run pytest tests/core-systemd -n 2
uv run pytest tests/coder-template -n 2
uv run pytest tests/devcontainer-base -n 2
```

The image tests run against the local `:ci` images, on two workers (`-n 2`) as in CI. Each image's promises are the
`.feature` files beside its tests ([ADR 0027](docs/adr/0027-image-tests-are-gherkin-features.md)).

The devcontainer base image's tests bring the image up from the privileged-mode snippet in
[docs/usage/devcontainer-base.md](docs/usage/devcontainer-base.md), so that snippet is tested documentation.

**The Coder template needs a manual check** before merging a change to it or its image, because CI has neither
Coder nor sysbox. Push the template under a scratch name, create a workspace from a repository you can push to,
and check:

1. The build log shows the container created with runtime `sysbox-runc`; the agent connects, and the startup
   script finishes. `systemctl --user status agent-services.target opencode claude-remote-control` shows the
   target active.
2. A secret reaches a service: define a Coder secret (say `PROBE_SECRET`), restart the workspace, and
   `systemctl --user show-environment | grep PROBE_SECRET` and
   `tr '\0' '\n' < /proc/$(systemctl --user show -p MainPID --value opencode)/environ | grep PROBE_SECRET` both
   find it.
3. `git commit` shows your Coder full name (or your username, if the account has no full name) and email;
   `git push` works with only the `GITHUB_TOKEN` secret.
4. A killed service restarts: `systemctl --user kill -s KILL opencode`, then within seconds it is active again
   with a new PID, `tmux -L opencode attach -r` shows the server, and the OpenCode button works (after
   `OPENCODE_PASSWORD`).
5. VS Code Desktop and code-server open the repository.
6. Home survives a rebuild: write a file in `~`, stop and start the workspace (or update it to a new template
   version), and the file is still there, while a `docker pull`ed image is gone
   ([ADR 0014](docs/adr/0014-no-engine-storage-volumes.md)).
7. Stopping the workspace finishes within the 60-second grace period, without Docker killing the container.
8. A running workspace comes back after the Docker host reboots (or `sudo systemctl restart docker` on it): the
   agent reconnects and the agent services are active again.

### Linting

[pre-commit](https://pre-commit.com/) runs every linter, hadolint, shellcheck, actionlint, ruff and Terraform
`fmt`/`validate` among them, from `.pre-commit-config.yaml`; `.github/workflows/lint.yml` runs it on every pull request,
and any finding fails it. The Python-packaged tools are pinned in `uv.lock`, the Terraform image in
`.pre-commit-config.yaml`. This repository's start hook installs the git hooks in a dev container or Coder workspace; elsewhere, or to run them all by hand:

```sh
uv run pre-commit install
uv run pre-commit run --all-files
```

### AI review

[quill-gha](https://github.com/plume-works/quill-gha) reviews every pull request as `plume-works-quill[bot]`, and
approves Renovate's without a review. Its README covers the labels that request or block a review, and the setup.

### How versions are updated

Everything is pinned, and a pin changes only through a pull request that passes the same build, test and `pr-N`
publish as any other, opened by [Renovate](https://docs.renovatebot.com/) ([`renovate.json`](renovate.json)).
Apt packages come from a dated snapshot of the Ubuntu archive ([ADR 0022](docs/adr/0022-all-inputs-are-pinned.md)).

To pin a new tool in a Dockerfile, put an `ARG <NAME>_VERSION` (a `<NAME>_VERSION = '…'` in an image test)
directly below a `# renovate:` comment, with no `v` prefix on the value:

```dockerfile
# renovate: datasource=github-releases depName=cli/cli extractVersion=^v(?<version>.+)$
ARG GH_VERSION=2.105.0
```
