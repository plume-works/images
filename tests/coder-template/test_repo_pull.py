import pytest
from pytest_bdd import given, parsers, scenarios, then, when
from support import eventually

scenarios('repo_pull.feature')

PULL = 'repo-pull.service'
TIMER = 'repo-pull.timer'


def git(workspace, directory: str, *args: str) -> str:
    identity = ('-c', 'user.name=image-test', '-c', 'user.email=image-test@example.com')
    return workspace.dev.out('git', '-C', directory, *identity, *args)


def head(workspace, directory: str) -> str:
    return git(workspace, directory, 'rev-parse', 'HEAD')


def wait_for_first_pull(workspace) -> None:
    # It starts with the agent services and would race with a change a scenario makes.
    eventually(60, lambda: workspace.user_unit(PULL, 'ExecMainExitTimestamp'), 'the main checkout was first pulled')


@pytest.fixture
def user_work(workspace):
    """The user's commit and uncommitted change."""
    git(workspace, workspace.repo, 'commit', '-q', '--allow-empty', '-m', 'mine')
    workspace.dev.run('sh', '-c', f'echo mine >>{workspace.repo}/.claude/settings.json')
    return head(workspace, workspace.repo), git(workspace, workspace.repo, 'diff')


@given("the repository's remote has a commit the main checkout lacks")
def remote_moves(workspace):
    wait_for_first_pull(workspace)
    workspace.dev.run('sh', '-c', f'echo new >{workspace.origin}/new')
    git(workspace, workspace.origin, 'add', 'new')
    git(workspace, workspace.origin, 'commit', '-q', '-m', 'new')
    assert head(workspace, workspace.origin) != head(workspace, workspace.repo)


@given('the user has a commit and an uncommitted change of their own in the main checkout')
def user_works(user_work):
    assert all(user_work)


@when('the main checkout is pulled')
def pull(workspace):
    workspace.dev.run('systemctl', '--user', 'start', PULL, check=False)


@then("the main checkout is at the remote's commit")
def followed(workspace):
    assert head(workspace, workspace.repo) == head(workspace, workspace.origin)
    assert workspace.dev.ok('test', '-f', f'{workspace.repo}/new')


@then("the main checkout's pull has succeeded")
def pull_succeeded(workspace):
    wait_for_first_pull(workspace)
    assert workspace.user_unit(PULL, 'Result') == 'success', workspace.journal(PULL)


@then(parsers.parse('a timer is due to pull the main checkout {minutes:d} minutes after its last pull'))
def timer_due(workspace, minutes):
    assert workspace.user_unit(TIMER, 'Unit') == PULL
    assert f'OnUnitInactiveUSec={minutes}min ;' in workspace.user_unit(TIMER, 'TimersMonotonic')
    eventually(
        10, lambda: workspace.user_unit(TIMER, 'NextElapseUSecMonotonic') != 'infinity', 'the next pull is scheduled'
    )


@then(parsers.parse('the pull fails, saying "{reason}"'))
def pull_failed(workspace, reason):
    assert workspace.user_failed(PULL)
    assert reason in workspace.journal(PULL)


@then("the user's commit and uncommitted change are still there")
def work_kept(workspace, user_work):
    assert (head(workspace, workspace.repo), git(workspace, workspace.repo, 'diff')) == user_work
