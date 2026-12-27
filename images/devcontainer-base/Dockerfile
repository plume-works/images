# CI (../docker-bake.hcl) always builds on this commit's core systemd image; the default serves plain local builds.
ARG BASE_IMAGE=ghcr.io/plume-works/core-systemd:edge
FROM ${BASE_IMAGE}

# Merged under the consumer's devcontainer.json. overrideCommand false keeps systemd as PID 1 (otherwise the
# editor's own keep-alive command replaces it).
# mise install (which trusts the checkout) runs on create, ahead of the consumer's own postCreateCommand, and at
# every start, to pick up a changed mise.toml. The start hook (ADR 0028) follows it at every start; it is looked up
# first because mise run fails the same way for a missing task as for a failing one. A failed install or hook stops
# the consumer's own lifecycle commands, unlike the Coder template, which starts its services anyway: those commands
# usually need the tools, so stopping here names the real cause.
# No mounts: the volumes are the consumer's choice (see docs/usage/devcontainer-base.md).
LABEL devcontainer.metadata='[{"remoteUser":"dev","overrideCommand":false,"onCreateCommand":"mise install","postStartCommand":"mise install && if mise tasks info pluwe-image-on-start >/dev/null 2>&1; then mise run pluwe-image-on-start; fi","customizations":{"vscode":{"extensions":["anthropic.claude-code"]}}}]'

# Plugin marketplaces clone over HTTPS, which the image's gh credential helper serves; there are no SSH keys.
ENV CLAUDE_CODE_PLUGIN_PREFER_HTTPS=1
