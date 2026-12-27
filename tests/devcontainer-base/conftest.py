import fcntl
import json
import os
import re
import shutil
import tempfile
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest
from pytest_bdd import given, parsers, then
from support import Container, diagnosed, image, live, mise_toml, sh, start_hook, system_state

# renovate: datasource=npm depName=@devcontainers/cli
DEVCONTAINER_CLI_VERSION = '0.93.0'

USAGE_DOC = Path(__file__).parents[2] / 'docs/usage/devcontainer-base.md'
SNIPPET = re.compile(r'<!-- image-test: privileged -->\s*```jsonc\n(.*?)^```', re.DOTALL | re.MULTILINE)


def devcontainer(*args: str, check: bool = True):
    # Hosted runners have Node, our own dev container has Bun.
    runner = ('npx', '--yes') if shutil.which('npx') else ('bunx',)
    # The CLI builds derived images (dev's UID, Features) on the image under test, which exists only in the local
    # image store. A docker-container builder (CI's setup-buildx-action) cannot see it.
    env = os.environ | {'BUILDX_BUILDER': 'default'}
    return sh(*runner, f'@devcontainers/cli@{DEVCONTAINER_CLI_VERSION}', *args, check=check, env=env)


@pytest.fixture(scope='session', autouse=True)
def devcontainer_cli():
    """Downloads the CLI once: workers that start together would otherwise install it over each other."""
    if not (shutil.which('npx') or shutil.which('bunx')):
        pytest.fail('neither npx nor bunx is on PATH; install Node or Bun to run the devcontainer CLI')
    with open(Path(tempfile.gettempdir()) / f'image-test-devcontainer-cli-{os.getuid()}.lock', 'w') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        devcontainer('--version')


class DevContainer:
    """A repository opened with the devcontainer CLI, the way a consumer does it.

    The image's metadata label is its interface, and a plain `docker run` would not read it.
    """

    def __init__(self, folder: Path, ref: str):
        self.folder = folder
        self.ref = ref
        self.container: Container | None = None
        # The snippet's named volumes: a failed rebuild removes the container but leaves them.
        self.volumes: set[str] = set()

    def configure(self, **extra) -> None:
        """Use the usage doc's privileged-mode snippet, naming the image under test."""
        snippet = SNIPPET.search(USAGE_DOC.read_text())
        assert snippet, f'no privileged-mode snippet in {USAGE_DOC}'
        config = json.loads(snippet[1])
        assert 'image' in config, f'the snippet names no image: {config}'
        directory = self.folder / '.devcontainer'
        directory.mkdir(exist_ok=True)
        (directory / 'devcontainer.json').write_text(json.dumps(config | {'image': self.ref} | extra))

    def ask_for_jq(self, version: str) -> None:
        (self.folder / 'mise.toml').write_text(mise_toml(version))

    def give_start_hook(self, command: str) -> None:
        (self.folder / 'mise.toml').write_text(start_hook(command))

    def read_configuration(self) -> dict:
        args = ('--workspace-folder', str(self.folder), '--include-merged-configuration')
        return json.loads(devcontainer('read-configuration', *args).stdout)

    def up(self, *args: str) -> None:
        done = devcontainer('up', '--workspace-folder', str(self.folder), *args, check=False)
        self.record()
        assert done.returncode == 0, f'devcontainer up failed: {done.stdout}{done.stderr[-5000:]}'
        result = json.loads(done.stdout.splitlines()[-1])
        assert result['outcome'] == 'success', result
        assert result['remoteUser'] == 'dev', result
        state = system_state(self)
        assert state == 'running', f"the system's state after devcontainer up is {state!r}"

    def rebuild(self) -> None:
        self.up('--remove-existing-container')

    def run(self, *cmd: str, check: bool = True):
        """Run a command the way an attached editor does: through the devcontainer CLI, as the remote user."""
        return devcontainer('exec', '--workspace-folder', str(self.folder), *cmd, check=check)

    def out(self, *cmd: str) -> str:
        return self.run(*cmd).stdout.strip()

    def container_ids(self) -> list[str]:
        label = f'label=devcontainer.local_folder={self.folder}'
        return sh('docker', 'ps', '-aq', '--filter', label).stdout.split()

    def record(self) -> None:
        self.forget()
        for name in self.container_ids():
            self.container = live[name] = Container(name)
            volumes = '{{range .Mounts}}{{if eq .Type "volume"}}{{.Name}} {{end}}{{end}}'
            self.volumes.update(self.container.inspect(volumes).split())

    def forget(self) -> None:
        if self.container:
            live.pop(self.container.name, None)

    def remove(self) -> None:
        self.record()
        self.forget()
        for name in self.container_ids():
            sh('docker', 'rm', '-f', name, check=False)
        for volume in self.volumes:
            sh('docker', 'volume', 'rm', volume, check=False)
        # The CLI's derived images are named after the workspace folder.
        derived = f'reference=vsc-{self.folder.name.lower()}-*'
        # By tag, not ID: another worker's image, built from the same inputs, may share the ID.
        for tag in sh('docker', 'images', '--format', '{{.Repository}}:{{.Tag}}', '--filter', derived).stdout.split():
            sh('docker', 'rmi', tag, check=False)


@contextmanager
def repository(ref: str) -> Iterator[DevContainer]:
    # Needs a Docker daemon that sees this machine's temporary directory (true wherever the daemon is local).
    with tempfile.TemporaryDirectory(prefix='image-test-') as parent:
        # The CLI names images after the folder, and alters a name Docker does not take: a temporary directory's own
        # name may hold such an underscore, and `remove` would then not find the images.
        folder = Path(parent) / f'image-test-{uuid.uuid4().hex[:12]}'
        folder.mkdir()
        made = DevContainer(folder, ref)
        made.configure()
        try:
            with diagnosed():
                yield made
        finally:
            made.remove()


@pytest.fixture(scope='session')
def ref():
    return image('devcontainer-base')


@given("a repository that uses the usage doc's snippet", target_fixture='repo')
def own_repository(ref):
    with repository(ref) as made:
        yield made


@pytest.fixture(scope='module')
def shared_repository(ref):
    with repository(ref) as made:
        made.ask_for_jq('1.7.1')
        made.up()
        yield made


@given('a repository opened in a dev container', target_fixture='repo')
def opened_repository(shared_repository):
    return shared_repository


@given(parsers.parse('its mise.toml asks for jq {version}'))
def asks_for_jq(repo, version):
    assert (repo.folder / 'mise.toml').read_text() == mise_toml(version)


@then(parsers.parse('it gets jq {version}'))
def gets_jq(repo, version):
    assert repo.out('jq', '--version') == f'jq-{version}'


@then(parsers.parse('{process} is the main process'))
def pid_1(repo, process):
    assert repo.out('ps', '-o', 'comm=', '-p', '1') == process
