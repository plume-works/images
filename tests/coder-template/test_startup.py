from pytest_bdd import given, parsers, scenarios, then, when
from support import eventually

scenarios('startup.feature')


@given(
    parsers.parse('a workspace whose template asks for the branch {branch}, which its repository lacks'),
    target_fixture='workspace',
)
def missing_branch(hand_over, branch):
    return hand_over(branch=branch)


@given(
    parsers.parse('a workspace whose repository asks for jq {version}, which does not exist'),
    target_fixture='workspace',
)
def missing_tool(hand_over, version):
    return hand_over(tools=version)


@given('a workspace whose Coder agent has a variable systemd does not accept', target_fixture='workspace')
def unacceptable_variable(hand_over):
    # How Python spells the byte 0xff; systemd takes only UTF-8.
    return hand_over(secrets={'IMAGE_TEST_BAD': '\udcff'})


@then('the agent services are not started')
def target_inactive(workspace):
    assert not workspace.user_active('agent-services.target')


@then(parsers.parse('the startup script failed, saying "{reason}"'))
def startup_failed(workspace, reason):
    status, log = workspace.startup()
    assert status, log
    assert reason in log


@given('its repository is not cloned')
def not_cloned(workspace):
    assert not workspace.dev.ok('test', '-e', workspace.repo)


@when('the user clones it from a terminal')
def clone(workspace):
    workspace.dev.run('git', 'clone', '-q', workspace.origin, workspace.repo)


@then("OpenCode's server answers")
def opencode_up(workspace):
    eventually(60, workspace.opencode_answers, "OpenCode's server answers")


@given('remote control has not got as far as asking for a sign-in')
def not_asked(workspace):
    assert not workspace.remote_control_asked_for_sign_in()


@then('remote control asks for a sign-in')
def asks_for_sign_in(workspace):
    eventually(60, workspace.remote_control_asked_for_sign_in, 'remote control asks for a sign-in')
