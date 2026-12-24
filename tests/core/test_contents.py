from pytest_bdd import parsers, scenarios, then
from support import SHELLS

scenarios('contents.feature')

USERS = ('root', 'dev')


@then('its default user is root')
def default_user(core):
    assert core.out('id', '-u') == '0'


@then('the homes of root and dev hold only shell start-up files')
def bare_homes(core):
    startup = ('.bashrc', '.profile', '.bash_logout')
    others = [arg for name in startup for arg in ('!', '-name', name)]
    assert core.out('find', '/root', '/home/dev', '-mindepth', '1', '-maxdepth', '1', *others) == ''


@then('dev is UID 1000 with bash and passwordless sudo')
def dev_user(core):
    assert core.out('id', '-u', 'dev') == '1000'
    assert core.out('getent', 'passwd', 'dev').endswith(':/bin/bash')
    assert core.out(*SHELLS['dev'], 'sudo -n id -u') == '0'


@then(parsers.parse('{tool} reports its version to root and to dev'))
def reports_version(core, tool):
    flag = '-V' if tool == 'tmux' else '--version'
    for user in USERS:
        assert core.out(*SHELLS[user], f'{tool} {flag} 2>&1'), f'{tool} reports no version as {user}'


@then(parsers.parse('{tool} is installed outside the homes'))
def system_wide(core, tool):
    for user in USERS:
        path = core.out(*SHELLS[user], f'readlink -f "$(command -v {tool})"')
        assert path.startswith('/'), f"{tool} is not on {user}'s PATH"
        assert not path.startswith(('/root/', '/home/')), f'{tool} is {path} for {user}'


@then('OpenCode is version 2')
def opencode_2(core):
    assert core.out('opencode', '--version').startswith('opencode v2.')


@then("python and python3 are Ubuntu's")
def ubuntu_python(core):
    for name in ('python', 'python3'):
        assert core.out('bash', '-c', f'readlink -f "$(command -v {name})"').startswith('/usr/bin/python3')


@then('Node.js is not installed')
def no_node(core):
    for name in ('node', 'nodejs', 'npm', 'npx'):
        assert not core.ok('bash', '-c', f'command -v {name}'), f'{name} is installed'
