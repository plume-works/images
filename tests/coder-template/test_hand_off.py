import json

import pytest
from pytest_bdd import given, scenarios, then, when
from support import SHIMS

scenarios('hand_off.feature')

REPO = '/home/dev/repo'
PLUGIN = 'wanted@test-market'


@pytest.fixture
def agent_saw(workspace):
    return workspace.dev.out('cat', '/home/dev/agent-saw').splitlines()


@then('the Coder agent ran as dev, with the token its template uploaded')
def agent_identity(agent_saw):
    assert agent_saw[:2] == ['dev', 'image-test-agent-token']


@then("the Coder agent looks for tools among mise's first")
def agent_path(agent_saw):
    assert agent_saw[2].startswith(f'{SHIMS}:')


@then('the agent services are started')
def target_active(workspace):
    assert workspace.user_active('agent-services.target')


@then("an agent service in the repository gets the repository's tools")
def service_tools(workspace):
    # Through sh, so the unit's own PATH finds jq: systemd-run resolves a bare name with the caller's PATH.
    run = ('systemd-run', '--user', '--wait', '--pipe', '--quiet', '-p', f'WorkingDirectory={REPO}')
    assert workspace.dev.out(*run, 'sh', '-c', 'jq --version') == 'jq-1.7.1'


@then("Claude's onboarding is completed")
def onboarded(workspace):
    assert workspace.json('.claude.json')['hasCompletedOnboarding'] is True


@then("remote control's consent is granted")
def consent(workspace):
    assert workspace.json('.claude.json')['remoteDialogSeen'] is True


@then('the repository is trusted')
def trusted(workspace):
    assert workspace.json('.claude.json')['projects'][REPO]['hasTrustDialogAccepted'] is True


@then('project MCP servers are approved for the whole workspace, not just for the repository')
def mcp_servers(workspace):
    assert 'enableAllProjectMcpServers' not in workspace.json('.claude.json')['projects'][REPO]
    assert workspace.json('.claude/settings.json')['enableAllProjectMcpServers'] is True


@then("Claude's two settings files are still links into the dotfiles checkout")
def still_links(workspace):
    assert workspace.dev.out('readlink', '/home/dev/.claude.json') == 'dotfiles/claude.json'
    assert workspace.dev.out('readlink', '/home/dev/.claude/settings.json') == '../dotfiles/settings.json'


@then("the checkout's file keeps the user's own key beside the approvals")
def own_key_kept(workspace):
    claude = workspace.json('dotfiles/claude.json')
    assert claude['mine'] == 'kept'
    assert claude['hasCompletedOnboarding'] is True


@then('the Claude default settings are written to the checkout, though it had no such file')
def defaults_written(workspace):
    settings = workspace.json('dotfiles/settings.json')
    # What pre-approval and the plugin install add on top.
    del settings['enableAllProjectMcpServers'], settings['extraKnownMarketplaces'], settings['enabledPlugins'][PLUGIN]
    defaults = workspace.dev.out('cat', '/usr/local/share/claude-code/default-settings.json')
    assert settings == json.loads(defaults)


@then('the plugin the repository enables is installed, and the one it leaves off is not')
def plugin_installed(workspace):
    installed = workspace.installed_plugins()
    assert PLUGIN in installed
    assert 'off@test-market' not in installed


@then('the plugin install succeeded')
def install_succeeded(workspace):
    assert workspace.user_unit('claude-repo-plugins.service', 'Result') == 'success'


@when('the steps that set Claude up run again')
def set_up_again(workspace):
    units = ('claude-default-settings.service', 'claude-pre-approval.service', 'claude-repo-plugins.service')
    workspace.dev.run('systemctl', '--user', 'restart', *units)


@given('another run of the plugin install is scheduled')
def run_scheduled(workspace):
    assert workspace.user_unit('claude-repo-plugins.timer', 'NextElapseUSecMonotonic') != 'infinity'


@when("the repository's plugin has a new version and the scheduled run comes")
def new_version(workspace):
    manifest = f'{REPO}/my market/wanted/.claude-plugin/plugin.json'
    workspace.dev.run('sed', '-i', 's/1.0.0/1.0.1/', manifest)
    workspace.dev.run('systemctl', '--user', 'start', 'claude-repo-plugins.service')


@then('the new version is installed')
def version_installed(workspace):
    assert workspace.installed_plugins()[PLUGIN][0]['version'] == '1.0.1'
