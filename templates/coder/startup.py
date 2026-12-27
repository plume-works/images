#!/usr/bin/python3 -I
# Runs as dev at each start, with the agent's environment. Coder secrets are in it, so the clone can use GITHUB_TOKEN
# through the image's git credential helper.
# Coder runs this as the shebang's words, then -c and the text, in the repository once it is cloned: -I keeps the
# repository's files from being imported as modules, and the full path keeps mise from choosing the Python.
import os
import subprocess
import sys

START_HOOK = 'pluwe-image-on-start'


def succeeds(*command: str, cwd: str | None = None) -> bool:
    try:
        return subprocess.run(command, check=False, cwd=cwd).returncode == 0
    except OSError as e:
        error(f'could not run {command[0]}: {e}')
        return False


def error(message: str) -> None:
    print(f'ERROR: {message}', file=sys.stderr, flush=True)


def prepare_repository() -> bool:
    url, branch, repo = os.environ['REPO_URL'], os.environ.get('REPO_BRANCH'), os.environ['REPO_DIR']
    if not os.path.isdir(f'{repo}/.git') and not succeeds(
        'git', 'clone', *(('--branch', branch) if branch else ()), url, repo
    ):
        at_branch = f' at branch {branch}' if branch else ''
        error(f"could not clone {url}{at_branch} into {repo} (see git's message above).")
        error('starting the agent services anyway; clone the repository from a terminal.')
        return False
    if os.environ['CLAUDE_PREAPPROVE_TRUST_WORKSPACE'] == 'true' and not succeeds('mise', 'install', cwd=repo):
        error(f"could not install the tools {repo}'s mise.toml lists (see mise's message above).")
        error(f'starting the agent services anyway; run mise install in {repo} from a terminal.')
        return False
    return True


def run_start_hook() -> bool:
    repo = os.environ['REPO_DIR']
    if os.environ['CLAUDE_PREAPPROVE_TRUST_WORKSPACE'] != 'true':
        return True
    # mise run fails the same way for a missing task as for a failing one.
    if subprocess.run(('mise', 'tasks', 'info', START_HOOK), check=False, cwd=repo, capture_output=True).returncode:
        return True
    if not succeeds('mise', 'run', START_HOOK, cwd=repo):
        error(f"{repo}'s start hook failed (see its output above).")
        error(f'starting the agent services anyway; run mise run {START_HOOK} in {repo} from a terminal.')
        return False
    return True


def hand_off() -> bool:
    # The whole environment, not a named list, so that a new Coder secret never needs a template change (ADR 0002).
    # systemctl refuses them all if one name is not a valid variable name.
    names = [name for name in os.environ if name.isascii() and name.isidentifier()]
    if not succeeds('systemctl', '--user', 'import-environment', *names):
        error("could not hand the environment to dev's systemd; not starting the agent services without it.")
        return False
    if not succeeds('systemctl', '--user', 'start', 'agent-services.target'):
        error('could not start the agent services.')
        return False
    return True


def main() -> int:
    # The repository is prepared before the hand-off, so the agent services start with its tools and setup in place. A
    # failure does not stop the hand-off, but still makes Coder show the startup script as failed.
    prepared = prepare_repository() and run_start_hook()
    return 0 if hand_off() and prepared else 1


if __name__ == '__main__':
    sys.exit(main())
