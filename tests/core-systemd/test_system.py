import pytest
from pytest_bdd import given, scenarios, then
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


@then('systemd is the main process')
def pid_1(system):
    assert system.out('ps', '-o', 'comm=', '-p', '1') == 'systemd'


@then('the default user is root')
def default_user(system):
    assert system.out('id', '-u') == '0'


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


@then("dev's systemd user manager is running")
def user_manager(system):
    assert system.ok('systemctl', 'is-active', '--quiet', 'user@1000.service')
    assert system.dev.out('systemctl', '--user', 'is-system-running', check=False) == 'running'


@then("dev's user services look for tools among mise's first")
def user_path(system):
    environment = system.dev.out('systemctl', '--user', 'show-environment').splitlines()
    assert any(line.startswith(f'PATH={SHIMS}:') for line in environment), environment


@then('dev can start an SSH agent and query it')
def ssh_agent(system):
    said = system.dev.says(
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


@then('the Docker cleanup runs daily')
def daily_cleanup(system):
    assert 'docker-prune.timer' in scheduled_timers(system)
    assert system.ok('systemctl', 'is-active', '--quiet', 'docker-prune.timer')
    calendar = system.out('systemctl', 'show', 'docker-prune.timer', '-p', 'TimersCalendar', '--value')
    assert 'OnCalendar=*-*-* 00:00:00' in calendar
