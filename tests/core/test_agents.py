from pytest_bdd import parsers, scenarios, then
from support import SHELLS, matches

scenarios('agents.feature')

# No network is needed: gh hands back the token it finds. Without a token git must fail, not hang on a prompt.
FILL = r'printf "protocol=https\nhost=github.com\n\n" | GIT_TERMINAL_PROMPT=0 timeout 20 git credential fill'


@then(parsers.parse('git, run by {user}, obtains its GitHub credential from {variable}'))
def credential(core, user, variable):
    said = core.says(*SHELLS[user], f'export {variable}=image-test-{variable}; {FILL}')
    assert matches(f'^password=image-test-{variable}$', said), said


@then(parsers.parse('git, run by {user} without a token, obtains no GitHub credential and does not hang'))
def no_credential(core, user):
    done = core.run(*SHELLS[user], f'unset GH_TOKEN GITHUB_TOKEN; {FILL}', check=False)
    assert done.returncode not in (0, 124), done.stdout


@then(parsers.parse('Claude Code has no MCP servers, plugins or sign-in for {user}'))
def bare_claude(core, user):
    # Built-in plugins ship inside the claude binary; only installed ones would come from the image.
    installed = 'claude plugin list --json | jq -c "map(select(.id | endswith(\\"@builtin\\") | not))"'
    for pattern, command in (
        ('^No MCP servers configured', 'claude mcp list'),
        (r'^\[\]$', installed),
        ('"loggedIn": false', 'claude auth status'),
    ):
        said = core.says(*SHELLS[user], command)
        assert matches(pattern, said), f'{command}: {said}'


@then(parsers.parse('OpenCode has no MCP servers, plugins or sign-in for {user}'))
def bare_opencode(core, user):
    for pattern, command in (
        ('^No MCP servers configured', 'mcp list'),
        ('^No plugins found', 'plugin list'),
        ('^No authenticated integrations', 'auth list'),
    ):
        # --standalone: otherwise the command leaves a per-user background server behind, on a fixed port that
        # root's and dev's would contend for.
        said = core.says(*SHELLS[user], f'timeout 60 opencode --standalone {command}')
        assert matches(pattern, said), f'{command}: {said}'


@then(parsers.parse('Claude Code refuses to update itself for {user}'))
def claude_update(core, user):
    said = core.says(*SHELLS[user], 'timeout 60 claude update')
    assert 'Updates are disabled' in said, said


@then('Claude Code refuses to update itself with an empty environment')
def claude_update_bare(core):
    said = core.says('env', '-i', 'PATH=/usr/local/bin:/usr/bin:/bin', 'HOME=/root', 'claude', 'update')
    assert 'Updates are disabled' in said, said


@then(parsers.parse('OpenCode skips its update check for {user}'))
def opencode_update(core, user):
    # OpenCode checks when its terminal UI starts, so the UI runs for a few seconds in a pseudo-terminal, with its
    # log on stderr.
    ui = 'cd /tmp && timeout 8 script -qec "opencode --standalone --print-logs 2>&1" /dev/null'
    said = core.says(*SHELLS[user], ui)
    assert 'message="update check skipped" reason=disabled' in said, said


@then(parsers.parse('mise refuses to update itself for {user}'))
def mise_update(core, user):
    said = core.says(*SHELLS[user], 'timeout 60 mise self-update --yes')
    assert 'cannot update' in said, said
