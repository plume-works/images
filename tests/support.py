import json
import re
import subprocess
import time
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from functools import cached_property

# In privileged mode (hosted runners have no sysbox) the inner engine's storage needs volumes: anonymous ones, which
# a stopped container keeps when it starts again.
ENGINE = ('--privileged', '-v', '/var/lib/docker')
SYSTEM = (*ENGINE, '-v', '/var/lib/containerd')

SHIMS = '/home/dev/.local/share/mise/shims'

# How a command line is run as each of the users the feature files name.
SHELLS = {
    'root': ('bash', '-c'),
    'dev': ('su', 'dev', '-c'),
    'a fresh login of dev': ('su', '-l', 'dev', '-c'),
}


def image(name: str) -> str:
    return f'ghcr.io/plume-works/{name}:ci'


def sh(*cmd: str, check: bool = True, **kwargs) -> subprocess.CompletedProcess:
    """Run a command to its end, and fail with its output if it fails, unless check is off."""
    kwargs.setdefault('timeout', 600)
    if 'input' not in kwargs:
        kwargs['stdin'] = subprocess.DEVNULL
    done = subprocess.run(cmd, check=False, capture_output=True, text=True, errors='replace', **kwargs)
    if check and done.returncode:
        raise AssertionError(f'{cmd} exited with {done.returncode}:\n{done.stdout}{done.stderr}')
    return done


@dataclass(frozen=True)
class Container:
    name: str
    exec_args: tuple[str, ...] = ()
    # Commands whose output explains a failure better than the system's own state does.
    diagnostics: tuple[tuple[str, ...], ...] = field(default=(), compare=False)

    def as_user(self, name: str) -> Container:
        """The same container, with commands run as a user, able to reach the user's systemd user manager."""
        uid = self.out('id', '-u', name)
        return replace(self, exec_args=('-u', name, '-e', f'XDG_RUNTIME_DIR=/run/user/{uid}'))

    @cached_property
    def dev(self) -> Container:
        return self.as_user('dev')

    def run(self, *cmd: str, check: bool = True, **kwargs) -> subprocess.CompletedProcess:
        interactive = ('-i',) if 'input' in kwargs else ()
        return sh('docker', 'exec', *interactive, *self.exec_args, self.name, *cmd, check=check, **kwargs)

    def out(self, *cmd: str, **kwargs) -> str:
        return self.run(*cmd, **kwargs).stdout.strip()

    def ok(self, *cmd: str) -> bool:
        return self.run(*cmd, check=False).returncode == 0

    def says(self, *cmd: str) -> str:
        """Everything the command prints, whatever its exit status."""
        done = self.run(*cmd, check=False)
        return done.stdout + done.stderr

    def inspect(self, template: str) -> str:
        return sh('docker', 'inspect', '-f', template, self.name).stdout.strip()

    def stop(self) -> None:
        sh('docker', 'stop', '-t', '60', self.name)

    def start(self) -> None:
        sh('docker', 'start', self.name)

    def wait_until_booted(self) -> None:
        state = system_state(self)
        assert state == 'running', f"the system's state after boot is {state!r}"
        failed = self.out('systemctl', '--failed', '--no-legend')
        assert not failed, f'units failed at boot: {failed}'


# Containers that exist now, for the failure report.
live: dict[str, Container] = {}


def diagnose(system: Container) -> str:
    commands = (
        ('systemctl', '--failed', '--no-pager'),
        *system.diagnostics,
        ('journalctl', '-b', '--no-pager', '-n', '50'),
    )
    try:
        if not system.ok('true'):
            return 'not running'
        return '\n'.join(f'$ {" ".join(command)}\n{system.says(*command)}' for command in commands)
    except subprocess.TimeoutExpired as e:
        # Raised further, it would replace the failure being reported.
        return str(e)


@contextmanager
def diagnosed() -> Iterator[None]:
    """Adds every live container's state to an error in setting one up: the failure report comes after its removal."""
    try:
        yield
    except Exception as e:
        for system in live.values():
            e.add_note(f'container {system.name}:\n{diagnose(system)}')
        raise


@contextmanager
def container(ref: str, *run_args: str, command: tuple[str, ...] = (), diagnostics=()) -> Iterator[Container]:
    """A container that is created but not started, removed with its volumes at the end."""
    made = Container(f'image-test-{uuid.uuid4().hex[:12]}', diagnostics=diagnostics)
    try:
        sh('docker', 'create', '--name', made.name, *run_args, ref, *command)
        live[made.name] = made
        with diagnosed():
            yield made
    finally:
        live.pop(made.name, None)
        sh('docker', 'rm', '-f', '--volumes', made.name, check=False)


@contextmanager
def booted(ref: str, **kwargs) -> Iterator[Container]:
    with container(ref, *SYSTEM, **kwargs) as system:
        system.start()
        system.wait_until_booted()
        yield system


def system_state(system: Container) -> str:
    """systemd's state once it has settled.

    PID 1 answers on the bus only after a moment; until then is-system-running prints nothing or "offline", which it
    also prints before PID 1 has marked itself booted. The timeout runs inside the container: one around the exec
    would not stop a hung exec.
    """
    state = ''
    for _ in range(30):
        state = system.run('timeout', '120', 'systemctl', 'is-system-running', '--wait', check=False).stdout.strip()
        if state not in ('', 'offline'):
            break
        time.sleep(1)
    return state


def eventually(seconds: float, condition: Callable[[], object], what: str) -> None:
    end = time.monotonic() + seconds
    while not condition():
        assert time.monotonic() < end, f'not within {seconds} seconds: {what}'
        time.sleep(0.1)


def home(system: Container, user: str) -> str:
    return system.out('getent', 'passwd', user).split(':')[5]


def start_hook(command: str) -> str:
    """The part of a repository's mise.toml that gives it a start hook."""
    return f'[tasks.pluwe-image-on-start]\nrun = {json.dumps(command)}\n'


def mise_toml(jq: str) -> str:
    """A repository's mise.toml. The [env] entry makes it one mise runs only once trusted, as plain [tools] pins are
    not. The jq is unpinned by Renovate: it only has to differ from the image's own."""
    return f'[env]\nIMAGE_TEST = "1"\n[tools]\njq = "{jq}"\n'


def matches(pattern: str, text: str) -> bool:
    return re.search(pattern, text, re.MULTILINE) is not None


def assert_runs_hello_world(run: Callable[..., str], *args: str) -> None:
    assert 'Hello from Docker!' in run('docker', 'run', '--rm', *args, 'hello-world')


def clean_up(system: Container, age: str | None = None, check: bool = True) -> subprocess.CompletedProcess:
    """Run the Docker cleanup, as shipped or with every kind's age (or "off") set to one value."""
    if age:
        kinds = ('STOPPED_CONTAINERS', 'ANONYMOUS_VOLUMES', 'NAMED_VOLUMES', 'IMAGES', 'BUILD_CACHE')
        dropin = '/run/systemd/system/docker-prune.service.d'
        settings = '[Service]\n' + ''.join(f'Environment=PRUNE_{kind}={age}\n' for kind in kinds)
        system.run('sh', '-c', f'mkdir -p {dropin} && cat >{dropin}/image-test.conf', input=settings)
        system.run('systemctl', 'daemon-reload')
    return system.run('systemctl', 'start', 'docker-prune.service', check=check)
