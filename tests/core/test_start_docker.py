import json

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


@pytest.fixture(scope='module')
def started(ref):
    with container(ref, *ENGINE, command=('sleep', 'infinity')) as made:
        made.start()
        made.run('start-docker')
        yield made


@given('an engine started with start-docker', target_fixture='core')
def engine(started, engine_pid):
    return started


@pytest.fixture(scope='module')
def engine_pid(started):
    return started.out('cat', '/run/docker.pid')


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


@then('the Docker CLI, Buildx and Compose answer')
def docker_tools(core):
    for command in ('--version', 'buildx version', 'compose version'):
        assert core.out('docker', *command.split())


@then('dev is in the docker group')
def docker_group(core):
    assert 'docker' in core.out('id', '-nG', 'dev').split()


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


@then("a new container's log is limited to 3 files of 10 MB")
def log_limit(core):
    created = core.out('docker', 'create', '-q', 'hello-world')
    log = json.loads(core.out('docker', 'inspect', '-f', '{{json .HostConfig.LogConfig}}', created))
    core.run('docker', 'rm', created)
    assert log['Type'] == 'json-file'
    assert (log['Config'].get('max-size'), log['Config'].get('max-file')) == ('10m', '3')


@then('the build cache is limited to 10 GiB')
def build_cache_limit(core):
    # The engine reads daemon.json's 10GB as 10 GiB.
    builder = core.out('docker', 'buildx', 'inspect')
    assert matches(r'Max Used Space:\s+10GiB', builder), builder


@then(parsers.parse('it fails, saying "{reason}"'))
def says_why(attempt, reason):
    assert attempt.returncode, 'start-docker succeeded'
    assert reason in attempt.stdout + attempt.stderr
