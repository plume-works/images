import pytest
from pytest_bdd import given, parsers, scenarios, then, when
from support import eventually

scenarios('coder_template.feature')

OPENCODE = 'opencode.service'
REPO_UPDATE = 'repo-update.service'
SHUT_DOWN = '/home/dev/template-test-shut-down'
RETRY = '--retry 30 --retry-delay 2 --retry-all-errors'


@pytest.fixture
def server(workspace):
    """The PID of OpenCode's server, once it answers: the process in its tmux pane, not the unit's own."""
    workspace.out(f'curl -fsS -o /dev/null {RETRY} localhost:4096')
    return workspace.out("tmux -L opencode display-message -p -t opencode '#{pane_pid}'")


@given("a workspace updated to this checkout's template from the live version", target_fixture='workspace')
def updated(updated_workspace):
    return updated_workspace


@given("a workspace of its own on this checkout's template", target_fixture='workspace')
def own(own_workspace):
    return own_workspace


@then('the startup script succeeded')
def startup_succeeded(workspace):
    assert workspace.agent()['lifecycle_state'] == 'ready', workspace.out('tail -20 /tmp/coder-startup-script.log')


@then('the agent services are started')
def agent_services_started(workspace):
    for unit in ('agent-services.target', OPENCODE):
        assert workspace.user_unit(unit, 'ActiveState') == 'active', unit


@then('remote control is running, or waiting to be tried again')
def remote_control_started(workspace):
    # Without a sign-in to Claude, it ends and is started again.
    assert workspace.user_unit('claude-remote-control.service', 'ActiveState') in ('active', 'activating')


@then("the repository's update has succeeded")
def repository_updated(workspace):
    eventually(780, lambda: workspace.user_unit(REPO_UPDATE, 'ActiveState') != 'activating', 'the update ends')
    # A unit that never ran would report success too.
    assert workspace.user_unit(REPO_UPDATE, 'ExecMainStartTimestamp'), 'the update never ran'
    journal = workspace.out(f'journalctl --user -u {REPO_UPDATE} -n 20 --no-pager -o cat')
    assert workspace.user_unit(REPO_UPDATE, 'Result') == 'success', journal


@then('code-server answers')
def code_server_answers(workspace):
    workspace.out(f'curl -fsS -o /dev/null {RETRY} localhost:13337/healthz')


@given('before the update, it had a file in home and a Docker image')
def had_file_and_image(workspace):
    assert workspace.content_before
    assert workspace.image_before


@then('the file is still there')
def file_kept(workspace):
    assert workspace.out(f'cat {workspace.file}') == workspace.content_before


@then('the Docker image is gone')
def image_gone(workspace):
    assert not workspace.out(f'docker images -q {workspace.image}')


@then("its container's runtime is sysbox")
def runs_under_sysbox(workspace):
    # Sysbox alone puts its own file system under /proc and /sys.
    workspace.out("grep -q '^sysboxfs ' /proc/mounts")


@given('its user has defined Coder secrets')
def has_secrets(secrets):
    assert secrets, 'define a Coder secret first'


@then("OpenCode's server has every one of them")
def secrets_reached(workspace, server, secrets):
    # Names only: the values must not leave the workspace.
    names = workspace.out(f"tr '\\n\\0' ' \\n' </proc/{server}/environ | cut -d= -f1").splitlines()
    missing = secrets - set(names)
    assert not missing


@then("a commit made in the repository has the Coder account's name and email")
def commit_identity(workspace, account):
    # On no branch, so that other scenarios do not see it.
    commit = workspace.out("git commit-tree -m 'Template test' HEAD^{tree}")
    expected = f'{account.get("name") or account["username"]} <{account["email"]}>'
    assert workspace.out(f"git show -s --format='%an <%ae>|%cn <%ce>' {commit}").split('|') == [expected, expected]


@given('its repository is on GitHub')
def on_github(workspace):
    assert workspace.out('git remote get-url origin').startswith('https://github.com/')


@given('its user has a GitHub token among their Coder secrets, and has not signed in to GitHub otherwise')
def only_the_token(workspace, secrets):
    assert secrets & {'GITHUB_TOKEN', 'GH_TOKEN'}
    workspace.out('! ls -d ~/.git-credentials ~/.config/gh/hosts.yml ~/.ssh/id_* 2>/dev/null | grep .')


@then('a branch can be pushed to the repository, and deleted again')
def push(workspace):
    # Without GIT_ASKPASS, through which the Coder agent offers the sign-in to GitHub linked to the Coder account.
    push = 'GIT_ASKPASS= GIT_TERMINAL_PROMPT=0 git push -q origin'
    delete = f'{push} --delete {workspace.name}'
    try:
        workspace.out(f'{push} HEAD:refs/heads/{workspace.name}')
    except BaseException:
        # It may have reached the remote all the same.
        workspace.out(f'{delete} || true')
        raise
    workspace.out(delete)


@given("OpenCode's server answers")
def server_answers(server):
    assert server


@when("OpenCode's server is killed", target_fixture='killed')
def kill_server(workspace, server):
    unit = workspace.user_unit(OPENCODE, 'MainPID')
    workspace.out(f'kill -KILL {server}')
    return unit


@then('a new OpenCode server answers')
def new_server_answers(workspace, killed):
    eventually(60, lambda: workspace.user_unit(OPENCODE, 'MainPID') not in ('0', killed), 'OpenCode is started again')
    workspace.out(f'curl -fsS -o /dev/null {RETRY} localhost:4096')


@given(parsers.parse('it runs a system service that takes {seconds:d} seconds to shut down'))
def slow_service(workspace, seconds):
    stop = f'ExecStop=/bin/sh -c "sleep {seconds}; touch {SHUT_DOWN}"'
    # Not a service of the user's: Ubuntu gives those 5 seconds between them.
    workspace.out(f"sudo systemd-run --unit=template-test -p '{stop}' sleep infinity")
    workspace.out('systemctl is-active template-test')
    workspace.out(f'! ls {SHUT_DOWN}')


@when('the workspace is stopped, and started again', target_fixture='stop_seconds')
def restarted(workspace):
    seconds = workspace.stop()
    workspace.start()
    return seconds


@then('the service had shut down completely')
def shut_down(workspace):
    workspace.out(f'ls {SHUT_DOWN}')


@then(parsers.parse('the stop took less than {seconds:d} seconds, after which Docker would have killed the container'))
def stopped_in_time(stop_seconds, seconds):
    assert stop_seconds < seconds, 'the time includes Terraform'
