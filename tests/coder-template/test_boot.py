import pytest
from pytest_bdd import given, scenarios, then
from support import booted

scenarios('boot.feature')


@pytest.fixture(scope='module')
def plain_system(ref):
    with booted(ref) as made:
        yield made


@given('a container that Coder uploaded nothing to', target_fixture='system')
def system(plain_system):
    return plain_system


@then('it is running with no failed units')
def clean_boot(system):
    system.wait_until_booted()


@then('the Coder agent is enabled but not running')
def agent_waits(system):
    assert system.out('systemctl', 'is-enabled', 'coder-agent.service') == 'enabled'
    assert not system.ok('systemctl', 'is-active', '--quiet', 'coder-agent.service')


@then('no agent service is running')
def nothing_started(system):
    for unit in ('agent-services.target', 'opencode.service', 'claude-remote-control.service'):
        assert not system.dev.ok('systemctl', '--user', 'is-active', '--quiet', unit), f'{unit} is active'
