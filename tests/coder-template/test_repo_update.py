import json

from pytest_bdd import given, parsers, scenarios, then, when
from support import eventually, mise_toml

scenarios('repo_update.feature')

UPDATE = 'repo-update.service'
TIMER = 'repo-update.timer'


def git(workspace, directory: str, *args: str) -> str:
    identity = ('-c', 'user.name=image-test', '-c', 'user.email=image-test@example.com')
    return workspace.dev.out('git', '-C', directory, *identity, *args)


def head(workspace, directory: str) -> str:
    return git(workspace, directory, 'rev-parse', 'HEAD')


def uncommitted_work(workspace) -> tuple[str, str]:
    work = head(workspace, workspace.repo), git(workspace, workspace.repo, 'diff', 'HEAD')
    assert all(work)
    return work


def write(workspace, path: str, content: str) -> None:
    workspace.dev.run('sh', '-c', 'cat >"$1"', 'sh', path, input=content)


def move_plugin(workspace, directory: str, version: str) -> None:
    manifest = workspace.plugin_manifest.replace(workspace.repo, directory, 1)
    write(workspace, manifest, json.dumps({'name': 'wanted', 'version': version}))


@given("the repository's remote has a commit the main checkout lacks")
def remote_moves(workspace):
    git(workspace, workspace.origin, 'commit', '-q', '--allow-empty', '-m', 'new')
    assert head(workspace, workspace.origin) != head(workspace, workspace.repo)


@given(parsers.parse("the repository's remote has a commit that moves the plugin to version {version}"))
def remote_moves_plugin(workspace, version):
    move_plugin(workspace, workspace.origin, version)
    git(workspace, workspace.origin, 'add', '-A')
    remote_moves(workspace)


@given(
    parsers.parse(
        "the repository's remote has a commit that asks for jq {jq} and moves the plugin to version {version}"
    )
)
def remote_asks_for_more(workspace, jq, version):
    write(workspace, f'{workspace.origin}/mise.toml', mise_toml(jq))
    remote_moves_plugin(workspace, version)


@given("the user's git stashes uncommitted changes around a merge")
def autostash(workspace):
    workspace.dev.run('git', 'config', '--global', 'merge.autoStash', 'true')


@given(parsers.parse('the user has an uncommitted move of the plugin to version {version}'), target_fixture='user_work')
def user_edits(workspace, version):
    move_plugin(workspace, workspace.repo, version)
    return uncommitted_work(workspace)


@given(
    parsers.parse('the user has a commit of their own and an uncommitted move of the plugin to version {version}'),
    target_fixture='user_work',
)
def user_works(workspace, version):
    git(workspace, workspace.repo, 'commit', '-q', '--allow-empty', '-m', 'mine')
    return user_edits(workspace, version)


@given(parsers.parse('the user has a file {name} in the main checkout, which their git ignores'))
def ignored_file(workspace, name):
    write(workspace, f'{workspace.repo}/.git/info/exclude', f'{name}\n')
    write(workspace, f'{workspace.repo}/{name}', 'mine')
    git(workspace, workspace.repo, 'check-ignore', name)


@given(parsers.parse("the repository's remote has a commit that adds a file {name}"))
def remote_adds_file(workspace, name):
    write(workspace, f'{workspace.origin}/{name}', 'theirs')
    git(workspace, workspace.origin, 'add', name)
    remote_moves(workspace)


@when('the repository is updated')
def update(workspace):
    workspace.dev.run('systemctl', '--user', 'start', UPDATE, check=False)


@then("the main checkout is at the remote's commit")
def followed(workspace):
    assert head(workspace, workspace.repo) == head(workspace, workspace.origin)


@then("the repository's update has succeeded")
def update_succeeded(workspace):
    workspace.assert_succeeded(UPDATE)


@then(parsers.parse('a timer is due to update the repository {minutes:d} minutes after its last update'))
def timer_due(workspace, minutes):
    assert workspace.user_unit(TIMER, 'Unit') == UPDATE
    assert f'OnUnitInactiveUSec={minutes}min ;' in workspace.user_unit(TIMER, 'TimersMonotonic')
    eventually(
        10, lambda: workspace.user_unit(TIMER, 'NextElapseUSecMonotonic') != 'infinity', 'the next update is scheduled'
    )


@then(parsers.parse('the update fails, saying "{reason}"'))
def update_failed(workspace, reason):
    assert workspace.user_failed(UPDATE)
    assert reason in workspace.journal(UPDATE)


@then("the main checkout's commit and uncommitted change are as they were")
def work_kept(workspace, user_work):
    assert uncommitted_work(workspace) == user_work


@then(parsers.parse("the user's file {name} is as it was"))
def ignored_file_kept(workspace, name):
    assert workspace.dev.out('cat', f'{workspace.repo}/{name}') == 'mine'


@given(parsers.parse('the user has amended a commit they had pushed to the branch {branch}'))
def amended_branch(workspace, branch):
    git(workspace, workspace.repo, 'switch', '-q', '-c', branch)
    git(workspace, workspace.repo, 'commit', '-q', '--allow-empty', '-m', 'mine')
    git(workspace, workspace.repo, 'push', '-q', '-u', 'origin', branch)
    git(workspace, workspace.repo, 'commit', '-q', '--amend', '--allow-empty', '-m', 'mine, amended')


@given(parsers.parse('someone else has pushed a commit to the branch {branch}'), target_fixture='other_commit')
def other_pushes(workspace, branch):
    # Without checking the branch out there: git refuses every push to a checked-out branch.
    commit = git(workspace, workspace.origin, 'commit-tree', f'{branch}^{{tree}}', '-p', branch, '-m', 'theirs')
    git(workspace, workspace.origin, 'branch', '-f', branch, commit)
    return commit


@given('the repository is updated, which fetches that commit')
def update_fetches(workspace, other_commit):
    update(workspace)
    assert git(workspace, workspace.repo, 'rev-parse', '@{upstream}') == other_commit


@given('the repository is updated, and the user takes that commit back with a soft reset', target_fixture='user_work')
def takes_back(workspace):
    update(workspace)
    followed(workspace)
    git(workspace, workspace.repo, 'reset', '-q', '--soft', 'HEAD~1')
    return uncommitted_work(workspace)


@given('the repository is updated, and the user takes that commit back, then pulls it by hand')
def takes_back_and_pulls(workspace):
    update(workspace)
    followed(workspace)
    git(workspace, workspace.repo, 'reset', '-q', '--hard', 'HEAD~1')
    git(workspace, workspace.repo, 'pull', '-q')
    followed(workspace)


@when(parsers.parse('the user pushes the branch {branch} with a bare force-with-lease'), target_fixture='push')
def push_with_lease(workspace, branch):
    return workspace.dev.run('git', '-C', workspace.repo, 'push', '--force-with-lease', 'origin', branch, check=False)


@then('the push is rejected')
def push_rejected(push):
    assert push.returncode
    assert 'rejected' in push.stderr


@then(parsers.parse("the remote's branch {branch} still has the other commit"))
def other_commit_kept(workspace, branch, other_commit):
    assert git(workspace, workspace.origin, 'rev-parse', branch) == other_commit


def remembered(workspace) -> list[str]:
    return [workspace.dev.out('cat', f'{workspace.repo}/.git/{name}') for name in ('FETCH_HEAD', 'ORIG_HEAD')]


@given("the user has fetched the remote's HEAD by name and reset away a commit of their own", target_fixture='marks')
def user_marks(workspace):
    git(workspace, workspace.repo, 'fetch', '-q', 'origin', 'HEAD')
    git(workspace, workspace.repo, 'commit', '-q', '--allow-empty', '-m', 'mine')
    mine = head(workspace, workspace.repo)
    git(workspace, workspace.repo, 'reset', '-q', '--hard', 'HEAD~1')
    marks = remembered(workspace)
    assert marks[1] == mine
    return marks


@then('FETCH_HEAD and ORIG_HEAD are as they were')
def marks_kept(workspace, marks):
    assert remembered(workspace) == marks


HOOK_RAN = '/home/dev/hook-ran'


@given(parsers.parse('the main checkout has the hooks {first} and {second}'))
def hooks(workspace, first, second):
    for name in (first, second):
        hook = f'{workspace.repo}/.git/hooks/{name}'
        write(workspace, hook, f'#!/bin/sh\ntouch {HOOK_RAN}\n')
        workspace.dev.run('chmod', '+x', hook)


@then('neither hook has run')
def hook_not_run(workspace):
    assert not workspace.dev.ok('test', '-e', HOOK_RAN)


@given("the user's git squashes merges into the branch checked out")
def squashes(workspace):
    branch = git(workspace, workspace.repo, 'branch', '--show-current')
    git(workspace, workspace.repo, 'config', f'branch.{branch}.mergeOptions', '--squash')


@given("the repository's remote has a commit with a Git LFS file whose content is missing", target_fixture='old_commit')
def remote_adds_lfs_file(workspace):
    pointer = f'version https://git-lfs.github.com/spec/v1\noid sha256:{"0" * 64}\nsize 4\n'
    write(workspace, f'{workspace.origin}/.gitattributes', '*.bin filter=lfs diff=lfs merge=lfs -text\n')
    write(workspace, f'{workspace.origin}/an-ordinary-file', 'new')
    write(workspace, f'{workspace.origin}/large.bin', pointer)
    git(workspace, workspace.origin, 'add', '-A')
    remote_moves(workspace)
    return head(workspace, workspace.repo)


@then('the main checkout is still at its old commit')
def not_moved(workspace, old_commit):
    assert head(workspace, workspace.repo) == old_commit


@then('the main checkout has no uncommitted change')
def no_change(workspace):
    assert not git(workspace, workspace.repo, 'status', '--porcelain')
