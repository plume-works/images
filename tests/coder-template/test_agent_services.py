import time

import pytest
from pytest_bdd import given, parsers, scenarios, then, when
from support import eventually

scenarios('agent_services.feature')

API = 'http://127.0.0.1:4096/api/info'
REMOTE_CONTROL = 'claude-remote-control.service'
TOKEN_REFUSED = 'full-scope login token'
SIGNED_OUT = 'You must be logged in to use Remote Control'
SESSION = '/home/dev/.claude/bridge-spawn/image-test-session'


@pytest.fixture
def server(workspace):
    """The PID of OpenCode's server, once it answers."""
    eventually(60, workspace.opencode_pid, "OpenCode's server runs in its pane")
    eventually(60, workspace.opencode_answers, "OpenCode's server answers with the user's password")
    return workspace.opencode_pid()


def http_status(workspace, url: str) -> str:
    return workspace.dev.out('curl', '-s', '-o', '/dev/null', '-w', '%{http_code}', url, check=False)


@then("OpenCode's server runs in the tmux named after its service")
def opencode_pane(server):
    assert server


@given(parsers.parse('its user defined the secret {name}'))
def secret(workspace, name):
    assert workspace.environment().get(name), f'{name} was not handed over'


@then(parsers.parse("OpenCode's server has the secret {name}"))
def secret_reached(workspace, server, name):
    environment = workspace.dev.out('cat', f'/proc/{server}/environ').split('\0')
    assert f'{name}={workspace.environment()[name]}' in environment


@then("OpenCode's API answers with that password")
def api_answers(workspace):
    assert workspace.opencode_answers()


@then("OpenCode's API refuses a request without it")
def api_guarded(workspace):
    assert http_status(workspace, API) == '401'


@then("OpenCode's web page answers without it, for Coder's health check")
def page_answers(workspace):
    assert http_status(workspace, 'http://127.0.0.1:4096/') == '200'


@given("OpenCode's server is up")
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


@then("a new OpenCode server answers with the user's password")
def server_back(workspace, killed):
    eventually(
        60,
        lambda: workspace.opencode_pid() not in (None, killed) and workspace.opencode_answers(),
        "OpenCode's server is restarted in a new pane",
    )


@given('nobody has signed in to Claude')
def signed_out(workspace):
    assert '"loggedIn": false' in workspace.dev.says('claude', 'auth', 'status')


@when(parsers.parse('remote control has been restarted {times:d} times'))
def remote_control_retried(workspace, times):
    eventually(
        90, lambda: int(workspace.user_unit(REMOTE_CONTROL, 'NRestarts')) >= times, 'remote control is restarted'
    )


@then('the journal shows it asking for a sign-in')
def asks_for_sign_in(workspace):
    # Its error reaches the journal only as its pane's last screen, which run-in-tmux reads from its tmux.
    assert SIGNED_OUT in workspace.journal(REMOTE_CONTROL)


@then('it has not given up')
def not_given_up(workspace):
    assert not workspace.user_failed(REMOTE_CONTROL)


@given('remote control refuses to start with that token')
def token_refused(workspace):
    # Should Claude Code word this differently one day, its absence from the journal would prove nothing.
    token = f'CLAUDE_CODE_OAUTH_TOKEN={workspace.environment()["CLAUDE_CODE_OAUTH_TOKEN"]}'
    said = workspace.dev.says('env', '-C', workspace.repo, token, 'timeout', '30', 'claude', 'remote-control')
    assert TOKEN_REFUSED in said, said


@then('the journal does not show it refusing the token')
def token_kept_back(workspace):
    assert TOKEN_REFUSED not in workspace.journal(REMOTE_CONTROL)


@given('the prompt scrubber is running')
def scrubber_running(workspace):
    assert workspace.user_active('claude-bridge-prompt-scrub.service')


@when('a remote control session starts with a cloud prompt')
def session_starts(workspace):
    files = f"echo cloud >{SESSION}/append-system-prompt.txt && echo '{{}}' >{SESSION}/mcp.json"
    workspace.dev.run('sh', '-c', f'mkdir {SESSION} && {files}')


@then("the session's prompt is emptied and its other files are left alone")
def prompt_emptied(workspace):
    prompt = ('stat', '-c', '%s', f'{SESSION}/append-system-prompt.txt')
    eventually(5, lambda: workspace.dev.out(*prompt) == '0', "the session's prompt is emptied")
    assert workspace.dev.out('cat', f'{SESSION}/mcp.json') == '{}'


@when(parsers.parse('an app that redraws its screen ends with exit status {status:d} under run-in-tmux'))
def redrawing_app(workspace, status):
    # Remote control redraws its status about once a second, but only once signed in: this stands in for it.
    app = r"""
      for i in $(seq 10); do printf "\033[1A\033[2Kstatus %s\n" "$i"; sleep 0.2; done
      echo stopping; exit "$0"
    """
    service = ('systemd-run', '--user', '-q', '--unit', 'redraw', '/usr/local/bin/run-in-tmux', 'redraw')
    workspace.dev.run(*service, 'sh', '-c', app, str(status))
    eventually(30, lambda: workspace.user_unit('redraw.service', 'ActiveState') == 'failed', 'the app ends')


@then(parsers.parse('its service reports exit status {status}'))
def exit_status(workspace, status):
    assert workspace.user_unit('redraw.service', 'ExecMainStatus') == status


@then("its service's journal holds exactly the app's last screen")
def last_screen(workspace):
    # What the service itself wrote, without systemd's own lines about it.
    wrote = ('journalctl', '--user', '_SYSTEMD_USER_UNIT=redraw.service', '--no-pager', '-q', '-o', 'cat')
    assert workspace.dev.out(*wrote) == 'status 10\nstopping'


@then("the app's tmux is gone")
def tmux_gone(workspace):
    assert not workspace.has_tmux('redraw')


@given("OpenCode's tmux is up")
def opencode_tmux_up(workspace):
    eventually(60, lambda: workspace.has_tmux('opencode'), "OpenCode's tmux is up")


@given('remote control stays up, as it does after a sign-in')
def remote_control_up(workspace):
    # Without a sign-in Claude Code exits at once, and its tmux with it, so a stand-in for it stays up.
    workspace.system.run(
        'sh',
        '-c',
        'rm /usr/local/bin/claude && cat >/usr/local/bin/claude && chmod +x /usr/local/bin/claude',
        input='#!/bin/sh\nexec sleep infinity\n',
    )
    workspace.dev.run('systemctl', '--user', 'restart', REMOTE_CONTROL)
    eventually(30, lambda: workspace.has_tmux('claude-remote-control'), "remote control's tmux is up")


@when('the agent services are stopped')
def stop_services(workspace):
    workspace.stop_services()


@then("OpenCode's tmux is gone")
def opencode_tmux_gone(workspace):
    assert not workspace.has_tmux('opencode')


@then("remote control's tmux is gone")
def remote_control_tmux_gone(workspace):
    assert not workspace.has_tmux('claude-remote-control')
