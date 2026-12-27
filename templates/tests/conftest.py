import json
import signal
import tempfile
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path

import pytest
from support import eventually, sh

LIVE_TEMPLATE = 'plume-works'
CHECKOUT = Path(__file__).parents[1] / 'coder'
SIGNALS = (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)


def pytest_addoption(parser):
    group = parser.getgroup('Coder template')
    group.addoption('--repo-url', help='HTTPS URL of a repository you can push to: workspaces clone it')
    group.addoption(
        '--template-variable',
        action='append',
        default=[],
        metavar='NAME=VALUE',
        help=f'a variable the {LIVE_TEMPLATE} template was pushed with, such as docker_socket; may be repeated',
    )
    group.addoption('--keep', action='store_true', help='keep the template and workspaces, to look into a failure')


def pytest_configure(config):
    # Python would end at once, leaving the template and workspaces on the deployment.
    for number in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(number, signal.default_int_handler)


def coder(*args: str) -> str:
    return sh('coder', *args, timeout=900).stdout


def coder_json(*args: str):
    return json.loads(coder(*args, '-o', 'json'))


@dataclass(frozen=True)
class Workspace:
    name: str
    # What the updated workspace held before its update: the content of a file in home, and the Docker images' IDs.
    file: str = '/home/dev/template-test-kept'
    content_before: str = ''
    images_before: str = ''

    def build(self) -> dict:
        (found,) = coder_json('list', '--search', f'name:{self.name}')
        return found['latest_build']

    def agent(self) -> dict:
        (agent,) = [agent for resource in self.build()['resources'] for agent in resource.get('agents') or []]
        return agent

    def wait_until_started(self) -> None:
        """Waits for the startup script to end, well or badly."""
        # coder ssh would wait for the agent without limit.
        eventually(180, lambda: self.agent()['status'] == 'connected', 'the Coder agent connects')
        ended = ('ready', 'start_error', 'start_timeout')
        eventually(900, lambda: self.agent()['lifecycle_state'] in ended, 'the startup script ends')

    def out(self, command: str, **kwargs) -> str:
        """The output of a command run in the repository, in a login shell as the user's terminals have."""
        script = f'cd "$REPO_DIR" && {{ {command}; }} 2>&1 </dev/null\n'
        kwargs.setdefault('timeout', 180)
        ssh = ('coder', 'ssh', '--wait=no', self.name, '--', 'bash', '-l', '-s')
        return sh(*ssh, input=script, **kwargs).stdout.strip()

    def stop(self) -> float:
        """Stops the workspace, and returns the seconds it took, Terraform included."""
        coder('stop', self.name, '-y')
        job = self.build()['job']
        # Not from its creation, which would count the wait for a free provisioner.
        started, completed = (datetime.fromisoformat(job[key]) for key in ('started_at', 'completed_at'))
        return (completed - started).total_seconds()

    def user_unit(self, unit: str, prop: str) -> str:
        return self.out(f'systemctl --user show -p {prop} --value {unit}')


@contextmanager
def deleted_after(request, *delete: str) -> Iterator[None]:
    try:
        yield
    finally:
        if request.config.getoption('keep'):
            print(f'kept; to delete: coder {" ".join(delete)}')
        else:
            # The coder command inherits this, so a second Ctrl-C does not stop it either.
            before = {number: signal.signal(number, signal.SIG_IGN) for number in SIGNALS}
            try:
                coder(*delete)
            finally:
                for number, handler in before.items():
                    signal.signal(number, handler)


@pytest.fixture(scope='session')
def template(request) -> Iterator[str]:
    """A template of the tests' own, with the live template's version as "live", and this checkout's active."""
    if not request.config.getoption('repo_url'):
        pytest.fail('--repo-url is needed: a repository you can push to', pytrace=False)
    name = f'template-test-{uuid.uuid4().hex[:8]}'
    variables = [f'--variable={v}' for v in request.config.getoption('template_variable')]
    with tempfile.TemporaryDirectory() as live, deleted_after(request, 'templates', 'delete', name, '-y'):
        coder('templates', 'pull', LIVE_TEMPLATE, live, '--version', 'active', '-y')
        coder('templates', 'push', name, '-d', live, '--name', 'live', '-y', *variables)
        coder('templates', 'push', name, '-d', str(CHECKOUT), '--name', 'checkout', '-y', *variables)
        yield name


@contextmanager
def created(request, template: str, version: str) -> Iterator[Workspace]:
    workspace = Workspace(f'template-test-{uuid.uuid4().hex[:8]}')
    repo = f'repo_url={request.config.getoption("repo_url")}'
    options = ('--template-version', version, '--parameter', repo, '--use-parameter-defaults', '-y')
    with deleted_after(request, 'delete', workspace.name, '-y'):
        coder('create', workspace.name, '-t', template, *options)
        workspace.wait_until_started()
        yield workspace


@pytest.fixture(scope='session')
def updated_workspace(request, template) -> Iterator[Workspace]:
    with created(request, template, 'live') as workspace:
        workspace.out(f'echo kept >{workspace.file} && docker pull -q hello-world')
        content, images = workspace.out(f'cat {workspace.file}'), workspace.out('docker images -q')
        coder('update', workspace.name, '--use-parameter-defaults')
        workspace.wait_until_started()
        yield replace(workspace, content_before=content, images_before=images)


@pytest.fixture
def own_workspace(request, template) -> Iterator[Workspace]:
    with created(request, template, 'checkout') as workspace:
        yield workspace


@pytest.fixture(scope='session')
def account() -> dict:
    return coder_json('users', 'show', 'me')


@pytest.fixture(scope='session')
def secrets() -> set[str]:
    """The environment variables the user's Coder secrets are defined as."""
    return {secret['env_name'] for secret in coder_json('secret', 'list') or [] if secret['env_name']}
