#!/usr/bin/env bash
# Runs as dev at each start, with the agent's environment. Coder secrets are in it, so the clone can use GITHUB_TOKEN
# through the image's git credential helper.
# The repository's tools are installed before the hand-off, so the agent services start with them; mise install
# trusts the checkout. A failed clone or install does not stop the hand-off: the agent services start anyway, and
# the script then exits non-zero so Coder shows the startup script as failed, with the reason in its log.
set -eu
ok=true
if [ ! -d "$REPO_DIR/.git" ] && ! git clone ${REPO_BRANCH:+--branch "$REPO_BRANCH"} "$REPO_URL" "$REPO_DIR"; then
  ok=false
  echo "ERROR: could not clone $REPO_URL${REPO_BRANCH:+ at branch $REPO_BRANCH} into $REPO_DIR (see git's message above)." >&2
  echo "ERROR: starting the agent services anyway; clone the repository from a terminal." >&2
elif [ "$CLAUDE_PREAPPROVE_TRUST_WORKSPACE" = true ] && ! (cd "$REPO_DIR" && mise install); then
  ok=false
  echo "ERROR: could not install the tools $REPO_DIR's mise.toml lists (see mise's message above)." >&2
  echo "ERROR: starting the agent services anyway; run mise install in $REPO_DIR from a terminal." >&2
fi
# The whole environment, not a named list, so that a new Coder secret never needs a template change (ADR 0002).
# shellcheck disable=SC2046 # one argument per name
systemctl --user import-environment $(compgen -e)
systemctl --user start agent-services.target
[ "$ok" = true ]
