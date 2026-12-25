import pytest
from pytest_bdd import given, parsers, scenarios, then
from support import SHIMS, assert_runs_hello_world, booted

scenarios('system.feature')


@pytest.fixture(scope='module')
def shared_system(ref):
    with booted(ref) as made:
        yield made


@given('a system that has finished booting', target_fixture='system')
def observed_system(shared_system):
    return shared_system


def scheduled_timers(system) -> str:
    # Without --all, only the timers that are scheduled to fire.
    return system.out('systemctl', 'list-timers', '--no-legend', '--no-pager')


@then('it is running with no failed units')
def clean_boot(system):
    system.wait_until_booted()


@then(parsers.parse('{process} is the main process'))
def pid_1(system, process):
    assert system.out('ps', '-o', 'comm=', '-p', '1') == process


@then(parsers.parse('the default user is {user}'))
def default_user(system, user):
    assert system.out('id', '-un') == user


@then('the journal holds entries, those of the Docker service included')
def journal(system):
    assert system.out('journalctl', '-b', '--no-pager', '-n', '5', '-q')
    assert system.out('journalctl', '-b', '--no-pager', '-u', 'docker.service', '-q')


@then('the journal holds nothing from the kernel log')
def no_kernel_log(system):
    # In privileged mode /dev/kmsg is the host's kernel log (under sysbox it is not pollable at all): kernel messages
    # in the journal mean journald reads it.
    assert system.out('journalctl', '-b', '--no-pager', '-q', '_TRANSPORT=kernel') == ''


@then('the Docker service is active')
def docker_service(system):
    assert system.ok('systemctl', 'is-active', '--quiet', 'docker.service')


@then('the engine runs a container to completion')
def runs_container(system):
    assert_runs_hello_world(system.out)


@given('nobody has logged in')
def no_login(system):
    # systemd gives the user manager its own session of class "manager"; that is not a login.
    sessions = system.out('loginctl', 'list-sessions', '--no-legend').splitlines()
    assert [s for s in sessions if s.split()[5:6] != ['manager']] == []


@then(parsers.parse("{user}'s systemd user manager is running"))
def user_manager(system, user):
    assert system.ok('systemctl', 'is-active', '--quiet', f'user@{system.out("id", "-u", user)}.service')
    assert system.as_user(user).out('systemctl', '--user', 'is-system-running', check=False) == 'running'


@then(parsers.parse("{user}'s user services look for tools among mise's first"))
def user_path(system, user):
    environment = system.as_user(user).out('systemctl', '--user', 'show-environment').splitlines()
    assert any(line.startswith(f'PATH={SHIMS}:') for line in environment), environment


@then(parsers.parse('{user} can start an SSH agent and query it'))
def ssh_agent(system, user):
    said = system.as_user(user).says(
        'sh',
        '-c',
        'ssh -V && eval "$(ssh-agent -a /tmp/image-test.sock)" >/dev/null && ssh-add -l; ssh-agent -k >/dev/null',
    )
    assert 'The agent has no identities' in said, said


@then('no operating system update is scheduled or running')
def no_updates(system):
    timers = scheduled_timers(system)
    for timer in ('apt-daily.timer', 'apt-daily-upgrade.timer', 'motd-news.timer'):
        assert timer not in timers
    assert not system.ok('systemctl', 'is-active', '--quiet', 'unattended-upgrades.service')


@then(parsers.parse('the Docker cleanup runs {schedule}'))
def cleanup_schedule(system, schedule):
    assert 'docker-prune.timer' in scheduled_timers(system)
    assert system.ok('systemctl', 'is-active', '--quiet', 'docker-prune.timer')
    calendar = system.out('systemctl', 'show', 'docker-prune.timer', '-p', 'TimersCalendar', '--value')
    expected = system.out('systemd-analyze', 'calendar', '--iterations=0', schedule)
    normalized = expected.split('Normalized form: ')[1].splitlines()[0]
    assert f'OnCalendar={normalized} ;' in calendar
