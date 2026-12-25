from pytest_bdd import given, parsers, scenarios, then, when
from support import matches

scenarios('choices.feature')

PLUGINS = 'claude-repo-plugins.service'


@given(
    "a workspace whose template switched off Claude pre-approval and the repository's plugins",
    target_fixture='workspace',
)
def choices_off(hand_over):
    return hand_over(approve=False, plugins=False)


@given(
    parsers.parse('a workspace whose template switched off trust, and whose repository asks for jq {version}'),
    target_fixture='workspace',
)
def untrusted_tools(hand_over, version):
    return hand_over(approve=False, plugins=False, tools=version)


def has_jq(workspace, version) -> bool:
    return workspace.dev.ok('mise', 'where', f'jq@{version}')


@given(parsers.parse('jq {version} is not installed'))
def jq_missing(workspace, version):
    assert not has_jq(workspace, version)


@when('the user runs mise install in the repository')
def mise_install(workspace):
    workspace.dev.run('env', '-C', workspace.repo, 'mise', 'install')


@then(parsers.parse('jq {version} is installed'))
def jq_installed(workspace, version):
    assert has_jq(workspace, version)


@given(
    'a workspace whose repository also enables a missing plugin and declares a malformed marketplace',
    target_fixture='workspace',
)
def broken_plugins(hand_over, repo_settings):
    # The broken ones come first, so that the good ones show the step carried on.
    broken = {'broken': {'source': {'source': 'github'}}}
    return hand_over(
        settings={
            'extraKnownMarketplaces': broken | repo_settings['extraKnownMarketplaces'],
            'enabledPlugins': {'missing@nowhere': True} | repo_settings['enabledPlugins'],
        }
    )


@given('a workspace whose repository leaves its enabled plugins null', target_fixture='workspace')
def null_plugins(hand_over, repo_settings):
    return hand_over(settings=repo_settings | {'enabledPlugins': None})


@when("the agent services are stopped, the user's Claude files deleted, and the agent services started again")
def start_afresh(workspace):
    workspace.stop_services()
    workspace.dev.run('rm', '-r', '/home/dev/.claude.json', '/home/dev/.claude')
    workspace.dev.run('systemctl', '--user', 'start', 'agent-services.target')


@then("only Claude's onboarding is granted")
def only_onboarding(workspace):
    claude = workspace.json('.claude.json')
    assert claude['hasCompletedOnboarding'] is True
    assert claude.get('remoteDialogSeen') is not True
    assert claude.get('projects', {}).get(workspace.repo, {}).get('hasTrustDialogAccepted') is not True
    assert 'enableAllProjectMcpServers' not in workspace.json('.claude/settings.json')


@then('no plugin is installed')
def no_plugins(workspace):
    assert not workspace.dev.ok('test', '-e', '/home/dev/.claude/plugins/installed_plugins.json')


@then("the user's Claude settings are exactly the Claude default settings")
def default_settings(workspace):
    defaults = '/usr/local/share/claude-code/default-settings.json'
    assert workspace.dev.ok('cmp', '-s', defaults, '/home/dev/.claude/settings.json')


@then('the plugin install fails, naming both')
def install_fails(workspace):
    assert workspace.user_failed(PLUGINS)
    journal = workspace.journal(PLUGINS)
    assert matches('^error: could not install the plugin missing@nowhere: ', journal), journal
    assert matches("^error: could not add the marketplace broken: KeyError: 'repo'$", journal), journal


@then("the repository's other plugin is installed")
def other_plugin(workspace):
    assert workspace.plugin in workspace.installed_plugins()


@then("Claude's other setup steps have run")
def other_steps(workspace):
    assert workspace.user_active('claude-default-settings.service')
    assert workspace.user_active('claude-pre-approval.service')
    assert workspace.json('.claude.json')['remoteDialogSeen'] is True


@then('remote control has not failed')
def remote_control(workspace):
    assert not workspace.user_failed('claude-remote-control.service')


@then('the plugin install succeeds')
def install_succeeds(workspace):
    # A unit that never ran would report success too.
    assert workspace.user_unit(PLUGINS, 'ExecMainStartTimestamp')
    assert workspace.user_unit(PLUGINS, 'Result') == 'success'
