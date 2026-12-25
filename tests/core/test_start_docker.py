import json
from contextlib import contextmanager

import pytest
from pytest_bdd import given, parsers, scenarios, then, when
from support import ENGINE, SHELLS, assert_runs_hello_world, container, matches, sh

scenarios('start_docker.feature')

BROKEN_SETUPS = {
    "with its storage on the container's overlay filesystem": (('--privileged',), ('start-docker',)),
    'in a container that is not privileged': (('-v', '/var/lib/docker'), ('start-docker',)),
    # The timeout is well under start-docker's own 60 s, so waiting that out fails with no message.
    'with an engine that exits at once': (
        ENGINE,
        ('sh', '-c', 'mkdir -p /etc/docker && echo "{" >/etc/docker/daemon.json && exec timeout 20 start-docker'),
    ),
}


@given('a privileged container with a volume for the engine', target_fixture='core')
def privileged(ref):
    with container(ref, *ENGINE, command=('sleep', 'infinity')) as made:
        made.start()
        yield made


@contextmanager
def started_engine(ref):
    with container(ref, *ENGINE, command=('sleep', 'infinity')) as made:
        made.start()
        made.run('start-docker')
        yield made


@pytest.fixture(scope='module')
def started(ref):
    with started_engine(ref) as made:
        yield made


@given('an engine started with start-docker', target_fixture='core')
def engine(started):
    return started


@pytest.fixture
def own_engine(ref):
    with started_engine(ref) as made:
        yield made


@pytest.fixture
def engine_pid(own_engine):
    return own_engine.out('cat', '/run/docker.pid')


# It asks for the PID so that it is read before the scenario runs start-docker again.
@given('an engine of its own started with start-docker', target_fixture='core')
def engine_to_keep(own_engine, engine_pid):
    return own_engine


@given('no engine is running')
def no_engine(core):
    assert not core.ok('docker', 'info')


@when(parsers.parse('{user} runs start-docker'))
def start_docker(core, user):
    core.run(*SHELLS[user], 'start-docker')


@when(parsers.parse('start-docker runs {where}'), target_fixture='attempt')
def broken_start(ref, where):
    run_args, command = BROKEN_SETUPS[where]
    return sh('docker', 'run', '--rm', *run_args, ref, *command, check=False)


@then(parsers.parse('{command} reports its version'))
def docker_tool(core, command):
    assert core.out(*command.split(), '--version' if command == 'docker' else 'version')


@then(parsers.parse('{user} is in the {group} group'))
def group_member(core, user, group):
    assert group in core.out('id', '-nG', user).split()


@then('the engine answers')
def engine_answers(core):
    core.run('docker', 'info')


@then('the same engine is still running')
def same_engine(core, engine_pid):
    assert core.out('cat', '/run/docker.pid') == engine_pid
    assert core.ok('kill', '-0', engine_pid)


@then(parsers.parse('{who} can run a container to completion'))
def runs_container(core, who):
    user = who.removesuffix(' with a memory limit')
    limit = () if user == who else ('--memory', '64m')
    assert_runs_hello_world(lambda *cmd: core.out(*SHELLS[user], ' '.join(cmd)), *limit)


@then(parsers.parse("a new container's log is limited to {files:d} files of {size:d} MB"))
def log_limit(core, files, size):
    created = core.out('docker', 'create', '-q', 'hello-world')
    log = json.loads(core.out('docker', 'inspect', '-f', '{{json .HostConfig.LogConfig}}', created))
    core.run('docker', 'rm', created)
    assert log['Type'] == 'json-file'
    assert (log['Config'].get('max-size'), log['Config'].get('max-file')) == (f'{size}m', str(files))


@then(parsers.parse('the build cache is limited to {size:d} GiB'))
def build_cache_limit(core, size):
    # The engine reads daemon.json's GB as GiB.
    builder = core.out('docker', 'buildx', 'inspect')
    assert matches(rf'Max Used Space:\s+{size}GiB', builder), builder


@then(parsers.parse('it fails, saying "{reason}"'))
def says_why(attempt, reason):
    assert attempt.returncode, 'start-docker succeeded'
    assert reason in attempt.stdout + attempt.stderr
