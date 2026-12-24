import json

import pytest
from pytest_bdd import given, parsers, scenarios, then, when
from support import SHIMS, mise_toml

scenarios('hand_off.feature')

REPO = '/home/dev/repo'
PLUGIN = 'wanted@test-market'


@pytest.fixture
def agent_saw(workspace):
    return workspace.dev.out('cat', '/home/dev/agent-saw').splitlines()


@then(parsers.parse('the Coder agent ran as {user}, with the token its template uploaded'))
def agent_identity(agent_saw, user):
    assert agent_saw[:2] == [user, 'image-test-agent-token']


@then("the Coder agent looks for tools among mise's first")
def agent_path(agent_saw):
    assert agent_saw[2].startswith(f'{SHIMS}:')


@then('the agent services are started')
def target_active(workspace):
    assert workspace.user_active('agent-services.target')


@given(parsers.parse('its repository asks for jq {version} in its mise.toml'))
def repository_tools(workspace, version):
    assert workspace.files['repo/mise.toml'] == mise_toml(version)


@then(parsers.parse("a service of dev's in the repository gets jq {version}"))
def service_tools(workspace, version):
    # Through sh, so the unit's own PATH finds jq: systemd-run resolves a bare name with the caller's PATH.
    run = ('systemd-run', '--user', '--wait', '--pipe', '--quiet', '-p', f'WorkingDirectory={REPO}')
    assert workspace.dev.out(*run, 'sh', '-c', 'jq --version') == f'jq-{version}'


@given('its template chose to pre-approve remote control and to trust the workspace')
def pre_approval_on(workspace):
    environment = workspace.environment()
    assert environment['CLAUDE_PREAPPROVE_REMOTE_CONTROL'] == 'true'
    assert environment['CLAUDE_PREAPPROVE_TRUST_WORKSPACE'] == 'true'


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


@given("the user's Claude files were links into a dotfiles checkout, which had no Claude settings yet")
def dotfiles(workspace):
    assert set(workspace.links) == {'.claude.json', '.claude/settings.json'}
    assert 'dotfiles/claude.json' in workspace.files
    assert 'dotfiles/settings.json' not in workspace.files


@then("the user's Claude files are still those links")
def still_links(workspace):
    for link, target in workspace.links.items():
        assert workspace.dev.out('readlink', f'/home/dev/{link}') == target


@then("the checkout's file keeps the user's own key beside the approvals")
def own_key_kept(workspace):
    claude = workspace.json('dotfiles/claude.json')
    before = json.loads(workspace.files['dotfiles/claude.json'])
    assert before and before.items() <= claude.items()
    assert claude['hasCompletedOnboarding'] is True


@then('the Claude default settings are written to the checkout')
def defaults_written(workspace):
    settings = workspace.json('dotfiles/settings.json')
    # What pre-approval and the plugin install add on top.
    del settings['enableAllProjectMcpServers'], settings['extraKnownMarketplaces'], settings['enabledPlugins'][PLUGIN]
    defaults = workspace.dev.out('cat', '/usr/local/share/claude-code/default-settings.json')
    assert settings == json.loads(defaults)


@given("its template chose to install the repository's plugins")
def plugins_on(workspace):
    assert workspace.environment()['CLAUDE_INSTALL_REPO_PLUGINS'] == 'true'


@given('its repository enables one plugin and leaves another off')
def repository_plugins(workspace):
    settings = json.loads(workspace.files['repo/.claude/settings.json'])
    assert settings['enabledPlugins'] == {PLUGIN: True, 'off@test-market': False}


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


@given('a timer is due to run the plugin install again')
def timer_due(workspace):
    assert workspace.user_unit('claude-repo-plugins.timer', 'NextElapseUSecMonotonic') != 'infinity'
    assert workspace.user_unit('claude-repo-plugins.timer', 'Unit') == 'claude-repo-plugins.service'


@when(parsers.parse("the repository's plugin moves to version {version} and the plugin install runs again"))
def new_version(workspace, version):
    manifest = f'{REPO}/my market/wanted/.claude-plugin/plugin.json'
    workspace.dev.run('sh', '-c', f'cat >"{manifest}"', input=json.dumps({'name': 'wanted', 'version': version}))
    workspace.dev.run('systemctl', '--user', 'start', 'claude-repo-plugins.service')


@given(parsers.parse("version {version} of the repository's plugin is installed"))
@then(parsers.parse("version {version} of the repository's plugin is installed"))
def version_installed(workspace, version):
    assert workspace.installed_plugins()[PLUGIN][0]['version'] == version
