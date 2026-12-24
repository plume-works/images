import time

from pytest_bdd import given, scenarios, then, when
from support import clean_up

scenarios('shutdown.feature')


@given('its engine runs a container that ignores requests to stop')
def stubborn_container(system):
    # sleep as PID 1 ignores SIGTERM, so the inner engine waits its own 10 s before killing it.
    system.run('docker', 'run', '-d', '--name', 'running', 'busybox', 'sleep', 'infinity')


@when('the container is stopped')
def stopped(system):
    system.stop()


@when('the container is stopped, and started again after a while')
def restarted(system):
    system.stop()
    # Long enough that the inner container is older than the age the cleanup is given below.
    time.sleep(30)
    system.start()
    system.wait_until_booted()


@then('systemd has shut down by itself')
def clean_shutdown(system):
    # systemd ends by calling reboot(2), which the kernel turns into 130. Where the call is refused, as in a container
    # run inside a sysbox one, systemd exits with 0 instead. 137 would mean the stop timed out and the container was
    # killed.
    assert system.inspect('{{.State.ExitCode}}') in ('0', '130')


@then('the engine is back')
def engine_back(system):
    system.run('docker', 'info')


@then('the Docker cleanup does not count the time the system was down')
def downtime_not_counted(system):
    # Less than the time since the shutdown, more than the time since the inner engine started.
    clean_up(system, '20s')
    assert system.ok('docker', 'inspect', 'running')


@then("the engine's container was stopped with the system and starts again")
def starts_again(system):
    assert system.out('docker', 'inspect', '-f', '{{.State.ExitCode}}', 'running') == '137'
    system.run('docker', 'start', 'running')
