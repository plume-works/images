from pytest_bdd import parsers, scenarios, then
from support import SHELLS

scenarios('contents.feature')

USERS = ('root', 'dev')


@then(parsers.parse('its default user is {user}'))
def default_user(core, user):
    assert core.out('id', '-un') == user


@then(parsers.parse('the home of {user} holds only shell start-up files'))
def bare_home(core, user):
    home = core.out('getent', 'passwd', user).split(':')[5]
    startup = ('.bashrc', '.profile', '.bash_logout')
    others = [arg for name in startup for arg in ('!', '-name', name)]
    assert core.out('find', home, '-mindepth', '1', '-maxdepth', '1', *others) == ''


@then(parsers.parse('{user} is UID {uid} with {shell} and passwordless sudo'))
def user_account(core, user, uid, shell):
    assert core.out('id', '-u', user) == uid
    assert core.out('getent', 'passwd', user).endswith(f':/bin/{shell}')
    assert core.out(*SHELLS[user], 'sudo -n id -u') == '0'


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


@then(parsers.parse('OpenCode is version {major}'))
def opencode_version(core, major):
    assert core.out('opencode', '--version').startswith(f'opencode v{major}.')


@then(parsers.parse("{command} is Ubuntu's Python"))
def ubuntu_python(core, command):
    assert core.out('bash', '-c', f'readlink -f "$(command -v {command})"').startswith('/usr/bin/python3')


@then(parsers.parse('{command} is not installed'))
def not_installed(core, command):
    assert not core.ok('bash', '-c', f'command -v {command}')
