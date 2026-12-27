#!/usr/bin/env python3
"""Check templates/coder on the Coder deployment you are signed in to, in a template and a workspace of its own.

The workspace starts on the plume-works template's active version and is then updated to this checkout's, as users'
workspaces will be. Both are deleted at the end.
"""

import argparse
import json
import shlex
import signal
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

LIVE_TEMPLATE = 'plume-works'
TEMPLATE_DIR = Path(__file__).resolve().parent.parent / 'templates/coder'
STOP_GRACE_SECONDS = 60
READY_TIMEOUT_SECONDS = 900
COMMAND_TIMEOUT_SECONDS = 180


class Failed(Exception):
    pass


def coder(*args: str) -> str:
    result = subprocess.run(('coder', *args), check=False, capture_output=True, text=True, stdin=subprocess.DEVNULL)
    if result.returncode:
        raise Failed(f'coder {" ".join(args)} failed:\n{(result.stdout + result.stderr).strip()}')
    return result.stdout


def wait_for(condition, seconds: float) -> bool:
    deadline = time.monotonic() + seconds
    while not condition():
        if time.monotonic() > deadline:
            return False
        time.sleep(2)
    return True


class Workspace:
    def __init__(self, name: str):
        self.name = name

    def build(self) -> dict:
        found = json.loads(coder('list', '--search', f'name:{self.name}', '-o', 'json'))
        if not found:
            raise Failed(f'there is no workspace {self.name}')
        return found[0]['latest_build']

    def agent(self) -> dict:
        agents = [agent for resource in self.build()['resources'] for agent in resource.get('agents') or []]
        if not agents:
            raise Failed('the workspace has no agent')
        return agents[0]

    def startup_state(self) -> str:
        """How the startup script ended, or 'starting' if it did not end in time."""
        wait_for(lambda: self.agent()['lifecycle_state'] not in ('created', 'starting'), READY_TIMEOUT_SECONDS)
        agent = self.agent()
        # Nothing can be checked without the agent, and coder ssh would wait for it.
        if agent['status'] != 'connected':
            raise Failed(f'the agent is not connected: its status is {agent["status"]}')
        return agent['lifecycle_state']

    def run(self, command: str) -> str:
        """The output of a command run in the repository, in a login shell as a user's terminal has."""
        try:
            result = subprocess.run(
                ('coder', 'ssh', '--wait=no', self.name, '--', 'bash', '-l', '-s'),
                check=False,
                capture_output=True,
                text=True,
                input=f'cd "$REPO_DIR" && {{ {command}; }} 2>&1 < /dev/null\n',
                timeout=COMMAND_TIMEOUT_SECONDS,
            )
        except subprocess.TimeoutExpired:
            raise Failed(f'{command}: no answer in {COMMAND_TIMEOUT_SECONDS} s') from None
        if result.returncode:
            # stderr is the coder CLI's own, and says why only when the command could not run.
            raise Failed(f'{command}: exit status {result.returncode}\n{result.stdout or result.stderr}')
        return result.stdout.strip()

    def unit(self, unit: str, prop: str) -> str:
        return self.run(f'systemctl --user show -p {prop} --value {unit}')


def expect(actual, expected, what: str) -> None:
    if actual != expected:
        raise Failed(f'{what}: expected {expected}, got {actual or "nothing"}')


def runs_under_sysbox(workspace: Workspace) -> None:
    workspace.run("grep -q '^sysboxfs ' /proc/mounts")


def agent_services_are_up(workspace: Workspace) -> None:
    for unit in ('agent-services.target', 'opencode.service'):
        expect(workspace.unit(unit, 'ActiveState'), 'active', unit)
    # Remote control is retried until the user signs in to Claude.
    state = workspace.unit('claude-remote-control.service', 'ActiveState')
    if state not in ('active', 'activating'):
        raise Failed(f'claude-remote-control.service is {state}')


def repository_is_updated(workspace: Workspace) -> None:
    unit = 'repo-update.service'
    wait_for(lambda: workspace.unit(unit, 'ActiveState') != 'activating', READY_TIMEOUT_SECONDS)
    # A unit that never ran has the result success too.
    if not workspace.unit(unit, 'ExecMainStartTimestamp'):
        raise Failed(f'{unit} never ran')
    if workspace.unit(unit, 'Result') != 'success':
        raise Failed(workspace.run(f'journalctl --user -u {unit} -n 20 --no-pager -o cat'))


def secrets_reach_opencode(workspace: Workspace) -> None:
    secrets = {s['env_name'] for s in json.loads(coder('secret', 'list', '-o', 'json')) or [] if s['env_name']}
    if not secrets:
        raise Failed('your Coder account has no secrets to check with')
    pid = workspace.unit('opencode.service', 'MainPID')
    # Names only: the values must not leave the workspace.
    names = workspace.run(f"tr '\\n\\0' ' \\n' < /proc/{pid}/environ | cut -d= -f1").splitlines()
    if missing := secrets - set(names):
        raise Failed(f'missing: {", ".join(sorted(missing))}')


def commits_carry_the_account(workspace: Workspace) -> None:
    user = json.loads(coder('users', 'show', 'me', '-o', 'json'))
    workspace.run("git commit -q --allow-empty -m 'Coder template check'")
    identity = f'{user.get("name") or user["username"]} <{user["email"]}>'
    expect(workspace.run("git log -1 --format='%an <%ae>'"), identity, 'the author')


def git_push_works(workspace: Workspace) -> None:
    branch = shlex.quote(workspace.name)
    delete = f'git push -q origin --delete {branch}'
    try:
        workspace.run(f'git push -q origin HEAD:refs/heads/{branch}')
    except Failed, KeyboardInterrupt:
        # It may have reached the remote all the same.
        try:
            workspace.run(delete)
        except Failed:
            print(f'Look for a branch {branch} left in the repository', file=sys.stderr)
        raise
    workspace.run(delete)


def killed_opencode_comes_back(workspace: Workspace) -> None:
    unit = 'opencode.service'
    old = workspace.unit(unit, 'MainPID')
    workspace.run(f'systemctl --user kill -s KILL {unit}')
    if not wait_for(lambda: workspace.unit(unit, 'MainPID') not in ('0', old), 30):
        raise Failed(f'{unit} was not started again')
    workspace.run('curl -fsS -o /dev/null --retry 15 --retry-delay 2 --retry-all-errors localhost:4096')


def code_server_answers(workspace: Workspace) -> None:
    workspace.run('curl -fsS -o /dev/null --retry 30 --retry-delay 2 --retry-all-errors localhost:13337/healthz')


def home_survived(workspace: Workspace) -> None:
    expect(workspace.run('cat ~/kept-over-update'), 'kept', 'the file written before the update')


def docker_images_did_not_survive(workspace: Workspace) -> None:
    if images := workspace.run('docker images -q'):
        raise Failed(f'still there: {images}')


def stops_within_the_grace_period(workspace: Workspace) -> None:
    coder('stop', workspace.name, '-y')
    job = workspace.build()['job']
    # From the start of the build, so that waiting for a free provisioner does not count.
    took = datetime.fromisoformat(job['completed_at']) - datetime.fromisoformat(job['started_at'])
    if took.total_seconds() >= STOP_GRACE_SECONDS:
        raise Failed(f'the stop, Terraform included, took {took.total_seconds():.0f} s')


CHECKS = {
    'the container runs under sysbox': runs_under_sysbox,
    'the agent services are up': agent_services_are_up,
    'the repository update succeeds': repository_is_updated,
    'Coder secrets reach OpenCode': secrets_reach_opencode,
    "commits carry the Coder account's name and email": commits_carry_the_account,
    'git push works with the token secret alone': git_push_works,
    'a killed OpenCode comes back': killed_opencode_comes_back,
    'code-server answers': code_server_answers,
    'home survives the update': home_survived,
    "the Docker engine's images do not survive it": docker_images_did_not_survive,
}


def passes(title: str, check, *args) -> bool:
    try:
        check(*args)
    except Failed as e:
        print(f'FAIL  {title}\n      ' + str(e).strip().replace('\n', '\n      '), flush=True)
        return False
    print(f'ok    {title}', flush=True)
    return True


def check_template(name: str, repo_url: str, variables: list[str], keep: bool, cleanup: list[tuple[str, ...]]) -> bool:
    workspace = Workspace(name)
    push = ('templates', 'push', name, '-y', *(f'--variable={v}' for v in variables))

    print(f'Creating the workspace {name} on the active version of {LIVE_TEMPLATE}', flush=True)
    with tempfile.TemporaryDirectory() as live:
        coder('templates', 'pull', LIVE_TEMPLATE, live, '--version', 'active', '-y')
        cleanup.append(('templates', 'delete', name, '-y'))
        coder(*push, '-d', live)
    cleanup.append(('delete', name, '-y'))
    coder('create', name, '-t', name, '--parameter', f'repo_url={repo_url}', '--use-parameter-defaults', '-y')
    workspace.startup_state()
    workspace.run('echo kept > ~/kept-over-update && docker pull -q hello-world')

    print("Updating it to this checkout's template", flush=True)
    coder(*push, '-d', str(TEMPLATE_DIR))
    coder('update', name, '--use-parameter-defaults')
    state = workspace.startup_state()
    results = [passes('the startup script succeeds', expect, state, 'ready', 'the state of the agent')]
    results += [passes(title, check, workspace) for title, check in CHECKS.items()]
    stops = 'it stops within the grace period'
    if keep and not all(results):
        # A stop removes the container, and with it what there is to look into.
        print(f'skip  {stops}', flush=True)
        return False
    results.append(passes(stops, stops_within_the_grace_period, workspace))
    return all(results)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('repo_url', help='HTTPS URL of a repository you can push to; a branch is pushed and deleted')
    parser.add_argument(
        '--variable',
        action='append',
        default=[],
        metavar='NAME=VALUE',
        help=f'a template variable {LIVE_TEMPLATE} was pushed with, such as docker_socket; may be repeated',
    )
    parser.add_argument('--keep', action='store_true', help='keep the template and workspace, to look into a failure')
    args = parser.parse_args()

    name = f'template-check-{time.strftime("%m%d-%H%M%S")}'
    cleanup: list[tuple[str, ...]] = []
    passed = False
    for number in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(number, signal.default_int_handler)
    try:
        passed = check_template(name, args.repo_url, args.variable, args.keep, cleanup)
    except (Failed, OSError) as e:
        print(f'ERROR: could not finish the check: {e}', file=sys.stderr)
    except KeyboardInterrupt:
        print('ERROR: interrupted', file=sys.stderr)
    finally:
        # The coder commands below inherit this, so that a second Ctrl-C does not stop them either.
        for number in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            signal.signal(number, signal.SIG_IGN)
        if args.keep:
            print(f'Kept the template and workspace {name}')
            cleanup.clear()
        for command in reversed(cleanup):
            try:
                coder(*command)
            except (Failed, OSError) as e:
                print(f'ERROR: could not clean up: {e}', file=sys.stderr)
                passed = False
    return 0 if passed else 1


if __name__ == '__main__':
    sys.exit(main())
