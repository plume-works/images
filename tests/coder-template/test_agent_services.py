import time

import pytest
from pytest_bdd import given, scenarios, then, when
from support import eventually

scenarios('agent_services.feature')

API = 'http://127.0.0.1:4096/api/info'
REMOTE_CONTROL = 'claude-remote-control.service'
SIGNED_OUT = 'You must be logged in to use Remote Control'
SESSION = '/home/dev/.claude/bridge-spawn/image-test-session'


@pytest.fixture
def server(workspace):
    """The PID of OpenCode's server, once it answers."""
    eventually(60, workspace.opencode_pid, "OpenCode's server runs in its pane")
    eventually(60, workspace.opencode_answers, "OpenCode's server answers with the password handed over")
    return workspace.opencode_pid()


def http_status(workspace, url: str) -> str:
    return workspace.dev.out('curl', '-s', '-o', '/dev/null', '-w', '%{http_code}', url, check=False)


@given('a workspace of its own handed over to its agent services', target_fixture='workspace')
def own_workspace(hand_over):
    return hand_over()


@then("OpenCode's server runs in the tmux named after its service")
def opencode_pane(server):
    assert server


@then('remote control runs in the tmux named after its service')
def remote_control_pane(workspace):
    # With no sign-in its pane lives about a second before each restart: too briefly to catch reliably. Its error
    # reaches the journal only as the pane's last screen, which run-in-tmux reads from the socket.
    eventually(60, lambda: SIGNED_OUT in workspace.journal(REMOTE_CONTROL), 'remote control asks for a sign-in')


@then("OpenCode's server has the variable the Coder agent handed over")
def variable_reached(workspace, server):
    environment = workspace.dev.out('cat', f'/proc/{server}/environ').split('\0')
    assert 'IMAGE_TEST_VAR=image-test-imported' in environment


@then("OpenCode's API answers with the password handed over")
def api_answers(server):
    assert server


@then("OpenCode's API refuses a request without it")
def api_guarded(workspace):
    assert http_status(workspace, API) == '401'


@then("OpenCode's web page answers without it, for Coder's health check")
def page_answers(workspace):
    assert http_status(workspace, 'http://127.0.0.1:4096/') == '200'


@when("OpenCode's server is up")
def server_up(server):
    assert server


@then('everything that listens does so on localhost only')
def localhost_only(workspace):
    # The image has no ss. /proc/net/tcp holds addresses in hex: 127.x.x.x ends in 7F, ::1 is 0...01000000. State 0A
    # is a listening socket.
    lines = workspace.system.out('cat', '/proc/net/tcp', '/proc/net/tcp6').splitlines()
    sockets = [line.split() for line in lines if 'local_address' not in line]
    listening = [fields[1].split(':')[0] for fields in sockets if fields[3] == '0A']
    assert listening
    outside = [a for a in listening if not (len(a) == 8 and a.endswith('7F')) and a != '0' * 24 + '01000000']
    assert not outside


@when("a user opens a window beside OpenCode's, and it ends", target_fixture='before')
def user_window(workspace, server):
    before = (workspace.user_unit('opencode.service', 'MainPID'), server)
    # A user attached without -r can do this.
    workspace.dev.run('tmux', '-L', 'opencode', 'new-window', '-d', '--', 'sh', '-c', 'echo extra-window; exit 4')
    time.sleep(3)
    return before


@then('the same OpenCode server is still running')
def undisturbed(workspace, before):
    assert (workspace.user_unit('opencode.service', 'MainPID'), workspace.opencode_pid()) == before
    assert workspace.opencode_answers()


@when("OpenCode's server is killed", target_fixture='killed')
def kill_server(workspace, server):
    workspace.dev.run('kill', '-9', server)
    return server


@then('a new OpenCode server answers with the password handed over')
def server_back(workspace, killed):
    eventually(
        60,
        lambda: workspace.opencode_pid() not in (None, killed) and workspace.opencode_answers(),
        "OpenCode's server is restarted in a new pane",
    )


@then('the agent services are still started')
def target_active(workspace):
    assert workspace.user_active('agent-services.target')


@when('remote control has been restarted twice for want of a sign-in')
def remote_control_retried(workspace):
    eventually(
        90, lambda: int(workspace.user_unit(REMOTE_CONTROL, 'NRestarts')) >= 2, 'remote control is restarted twice'
    )
    assert SIGNED_OUT in workspace.journal(REMOTE_CONTROL)


@then('it has not given up')
def not_given_up(workspace):
    assert not workspace.user_failed(REMOTE_CONTROL)


@then('it never saw the long-lived token that would stop it')
def token_kept_back(workspace):
    # With the variable its error would say a full-scope login token is required.
    assert 'full-scope login token' not in workspace.journal(REMOTE_CONTROL)


@when('a remote control session starts with a cloud prompt')
def session_starts(workspace):
    assert workspace.user_active('claude-bridge-prompt-scrub.service')
    files = f"echo cloud >{SESSION}/append-system-prompt.txt && echo '{{}}' >{SESSION}/mcp.json"
    workspace.dev.run('sh', '-c', f'mkdir {SESSION} && {files}')


@then("the session's prompt is emptied and its other files are left alone")
def prompt_emptied(workspace):
    prompt = ('stat', '-c', '%s', f'{SESSION}/append-system-prompt.txt')
    eventually(5, lambda: workspace.dev.out(*prompt) == '0', "the session's prompt is emptied")
    assert workspace.dev.out('cat', f'{SESSION}/mcp.json') == '{}'


@when('an app that redraws its screen ends with an error under an agent service')
def redrawing_app(workspace):
    # Remote control redraws its status about once a second, but only once signed in: this stands in for it.
    app = r"""
      for i in $(seq 10); do printf "\033[1A\033[2Kstatus %s\n" "$i"; sleep 0.2; done
      echo stopping; exit 3"""
    service = ('systemd-run', '--user', '-q', '--unit', 'redraw', '/usr/local/bin/run-in-tmux', 'redraw')
    workspace.dev.run(*service, 'sh', '-c', app)
    eventually(30, lambda: workspace.user_unit('redraw.service', 'ActiveState') == 'failed', 'the app ends')


@then("the service reports the app's exit status")
def exit_status(workspace):
    assert workspace.user_unit('redraw.service', 'ExecMainStatus') == '3'


@then("the service's journal holds exactly the app's last screen")
def last_screen(workspace):
    # What the service itself wrote, without systemd's own lines about it.
    wrote = ('journalctl', '--user', '_SYSTEMD_USER_UNIT=redraw.service', '--no-pager', '-q', '-o', 'cat')
    assert workspace.dev.out(*wrote) == 'status 10\nstopping'


@then("the app's tmux is gone")
def tmux_gone(workspace):
    assert not workspace.has_tmux('redraw')


@when('the agent services are stopped')
def stop_services(workspace):
    eventually(60, lambda: workspace.has_tmux('opencode'), "OpenCode's tmux is up")
    workspace.dev.run('systemctl', '--user', 'stop', 'agent-services.target')


@then("no agent service's tmux is left")
def no_tmux_left(workspace):
    assert not workspace.has_tmux('opencode')
    assert not workspace.has_tmux('claude-remote-control')
