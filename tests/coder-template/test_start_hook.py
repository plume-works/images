from pytest_bdd import given, parsers, scenarios, then

scenarios('start_hook.feature')

NOTES = '/home/dev/start-hook-notes'
NOTE = (
    f'{{ id -un; pwd; jq --version; echo "$IMAGE_TEST_VAR"; '
    f'systemctl --user is-active agent-services.target || true; }} >{NOTES}'
)


@given(
    parsers.parse('a workspace whose repository asks for jq {version} and has a start hook that notes what it finds'),
    target_fixture='workspace',
)
def noting_hook(hand_over, version):
    return hand_over(tools=version, hook=NOTE)


@given('a workspace whose repository has a start hook that fails', target_fixture='workspace')
def failing_hook(hand_over):
    return hand_over(hook='false')


@given(
    parsers.parse('a workspace whose repository has a start hook, and asks for jq {version}, which does not exist'),
    target_fixture='workspace',
)
def hook_without_tools(hand_over, version):
    return hand_over(tools=version, hook=NOTE)


@given(
    'a workspace whose template switched off trust, and whose repository has a start hook', target_fixture='workspace'
)
def untrusted_hook(hand_over):
    return hand_over(approve=False, plugins=False, hook=NOTE)


def notes(workspace) -> list[str]:
    return workspace.dev.out('cat', NOTES).splitlines()


@then(parsers.parse('the start hook ran as {user} in the repository'))
def ran_as(workspace, user):
    assert notes(workspace)[:2] == [user, workspace.repo]


@then(parsers.parse('the start hook found jq {version}'))
def found_jq(workspace, version):
    assert notes(workspace)[2] == f'jq-{version}'


@then("the start hook found the Coder agent's environment")
def found_environment(workspace):
    assert notes(workspace)[3] == workspace.environment()['IMAGE_TEST_VAR'] != ''


@then('the start hook found the agent services not started')
def found_services_inactive(workspace):
    assert notes(workspace)[4] == 'inactive'


@then(parsers.parse('the startup script did not say "{text}"'))
def startup_silent(workspace, text):
    # mise run fails on the missing tools too, before the hook's own commands.
    assert text not in workspace.startup()[1]


@then('the start hook has not run')
def not_run(workspace):
    assert not workspace.dev.ok('test', '-e', NOTES)
