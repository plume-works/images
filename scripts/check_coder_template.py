#!/usr/bin/env python3
"""Check templates/coder on the Coder deployment you are signed in to, in a template and a workspace of its own.

The workspace starts on the plume-works template's active version and is then updated to this checkout's, as users'
workspaces will be. Both are deleted at the end.
"""

import argparse
import json
import shlex
import subprocess
import sys
import tempfile
import time
from pathlib import Path

LIVE_TEMPLATE = 'plume-works'
TEMPLATE_DIR = Path(__file__).resolve().parent.parent / 'templates/coder'
STOP_GRACE_SECONDS = 60
READY_TIMEOUT_SECONDS = 900

PREPARE = """
echo kept > ~/kept-over-update
docker pull -q hello-world
"""

CHECKS = {
    'the container runs under sysbox': "grep -q '^sysboxfs ' /proc/mounts",
    'the agent services are active': """
        systemctl --user is-active agent-services.target opencode
        [ "$(systemctl --user is-active claude-remote-control)" != failed ]
    """,
    'the repository update succeeds': """
        while [ "$(systemctl --user is-active repo-update)" = activating ]; do sleep 1; done
        [ "$(systemctl --user show -p Result --value repo-update)" = success ] && exit 0
        journalctl --user -u repo-update -n 20 --no-pager -o cat
        exit 1
    """,
    'Coder secrets reach OpenCode': """
        pid=$(systemctl --user show -p MainPID --value opencode)
        [ -n "$SECRETS" ] || { echo 'your Coder account has no secrets to check with'; exit 1; }
        for name in $SECRETS; do
            tr '\\0' '\\n' < "/proc/$pid/environ" | grep -q "^$name=" || { echo "$name is missing"; exit 1; }
        done
    """,
    "commits carry the Coder account's name and email": """
        git commit -q --allow-empty -m 'Coder template check'
        git log -1 --format='%an <%ae>' | tee /dev/stderr | grep -qxF "$IDENTITY"
    """,
    'git push works with the token secret alone': """
        git push -q origin "HEAD:refs/heads/$CHECK_NAME"
        git push -q origin --delete "$CHECK_NAME"
    """,
    'a killed OpenCode comes back': """
        old=$(systemctl --user show -p MainPID --value opencode)
        systemctl --user kill -s KILL opencode
        for _ in $(seq 30); do
            sleep 1
            new=$(systemctl --user show -p MainPID --value opencode)
            [ "$new" != 0 ] && [ "$new" != "$old" ] && curl -fsS -o /dev/null localhost:4096 && exit 0
        done
        exit 1
    """,
    'code-server answers': 'curl -fsS --retry 30 --retry-delay 2 --retry-all-errors localhost:13337/healthz',
    'home survives the update': 'grep -x kept ~/kept-over-update',
    "the Docker engine's images do not survive it": '[ -z "$(docker images -q)" ]',
}


def coder(*args: str) -> str:
    result = subprocess.run(('coder', *args), check=False, capture_output=True, text=True, stdin=subprocess.DEVNULL)
    if result.returncode:
        raise RuntimeError(f'coder {" ".join(args)} failed:\n{(result.stdout + result.stderr).strip()}')
    return result.stdout


def in_workspace(name: str, script: str, **variables: str) -> tuple[bool, str]:
    exports = ''.join(f'export {key}={shlex.quote(value)}\n' for key, value in variables.items())
    ran = subprocess.run(
        ('coder', 'ssh', '--wait=no', name, '--', 'bash', '-l', '-s'),
        check=False,
        capture_output=True,
        text=True,
        # The commands of a script must not read the rest of it, hence the function.
        input=f'{exports}check() {{\nset -e\ncd "$REPO_DIR"\n{script}\n}}\n(check) < /dev/null 2>&1\n',
    )
    # stderr is the coder CLI's own: notices on every call, and the reason only when the script could not run.
    return ran.returncode == 0, ran.stdout or ran.stderr


def startup_state(name: str) -> str:
    deadline = time.monotonic() + READY_TIMEOUT_SECONDS
    while True:
        workspace = next(w for w in json.loads(coder('list', '--search', f'name:{name}', '-o', 'json')))
        agents = [a for r in workspace['latest_build']['resources'] for a in r.get('agents') or []]
        state = agents[0]['lifecycle_state'] if agents else 'no agent'
        if state not in ('created', 'starting', 'no agent') or time.monotonic() > deadline:
            return state
        time.sleep(3)


def report(title: str, passed: bool, detail: str = '') -> bool:
    print(f'{"ok  " if passed else "FAIL"}  {title}', flush=True)
    if not passed and detail.strip():
        print('      ' + detail.strip().replace('\n', '\n      '), flush=True)
    return passed


def check(name: str, repo_url: str, cleanup: list[tuple[str, ...]]) -> bool:
    user = json.loads(coder('users', 'show', 'me', '-o', 'json'))
    secrets = [s['env_name'] for s in json.loads(coder('secret', 'list', '-o', 'json')) or [] if s['env_name']]

    print(f'Creating the workspace {name} on the active version of {LIVE_TEMPLATE}', flush=True)
    with tempfile.TemporaryDirectory() as live:
        coder('templates', 'pull', LIVE_TEMPLATE, live, '--version', 'active', '-y')
        cleanup.append(('templates', 'delete', name, '-y'))
        coder('templates', 'push', name, '-d', live, '-y')
    cleanup.append(('delete', name, '-y'))
    coder('create', name, '-t', name, '--parameter', f'repo_url={repo_url}', '--use-parameter-defaults', '-y')
    startup_state(name)
    prepared, output = in_workspace(name, PREPARE)
    if not prepared:
        raise RuntimeError(f'could not prepare the workspace:\n{output.strip()}')

    print("Updating it to this checkout's template", flush=True)
    coder('templates', 'push', name, '-d', str(TEMPLATE_DIR), '-y')
    coder('update', name)
    state = startup_state(name)
    results = [report('the startup script succeeds', state == 'ready', f'the agent is in state {state}')]
    variables = {
        'CHECK_NAME': name,
        'SECRETS': ' '.join(secrets),
        'IDENTITY': f'{user.get("name") or user["username"]} <{user["email"]}>',
    }
    for title, script in CHECKS.items():
        results.append(report(title, *in_workspace(name, script, **variables)))

    started = time.monotonic()
    coder('stop', name, '-y')
    took = time.monotonic() - started
    results.append(report('it stops within the grace period', took < STOP_GRACE_SECONDS, f'it took {took:.0f} s'))
    return all(results)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('repo_url', help='HTTPS URL of a repository you can push to; a branch is pushed and deleted')
    parser.add_argument('--keep', action='store_true', help='keep the template and workspace, to look into a failure')
    args = parser.parse_args()

    name = f'template-check-{time.strftime("%m%d-%H%M%S")}'
    cleanup: list[tuple[str, ...]] = []
    passed = False
    try:
        passed = check(name, args.repo_url, cleanup)
    except (OSError, RuntimeError) as e:
        print(f'ERROR: could not finish the check: {e}', file=sys.stderr)
    except KeyboardInterrupt:
        print('ERROR: interrupted', file=sys.stderr)
    finally:
        if args.keep:
            print(f'Kept the template and workspace {name}')
            cleanup.clear()
        for command in reversed(cleanup):
            try:
                coder(*command)
            except (OSError, RuntimeError) as e:
                print(f'ERROR: could not clean up: {e}', file=sys.stderr)
                passed = False
    return 0 if passed else 1


if __name__ == '__main__':
    sys.exit(main())
