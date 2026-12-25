import pytest
from pytest_bdd import given, parsers, scenarios, then
from support import SHELLS, container, home, mise_toml

scenarios('mise.feature')

JQ = '1.7.1'
INSTALLERS = ('dev', 'root')  # in this order, so that root's install could disturb dev's home
CHECKOUTS = {
    'dev': '/tmp/checkout-dev',
    'root': '/tmp/checkout-root',
    'a fresh login of dev': '/tmp/checkout-dev',
}


@pytest.fixture(scope='module')
def installed(ref):
    with container(ref, command=('sleep', 'infinity')) as made:
        made.start()
        for user in INSTALLERS:
            made.run(*SHELLS[user], f'mkdir {CHECKOUTS[user]} && cat >{CHECKOUTS[user]}/mise.toml', input=mise_toml(JQ))
            made.run(*SHELLS[user], f'cd {CHECKOUTS[user]} && mise install -q')
        yield made


@given(
    parsers.parse(
        "{first:w} and {second:w} have each installed jq {version} from a checkout's mise.toml, "
        'with no terminal to answer questions'
    ),
    target_fixture='core',
)
def checkouts(installed, first, second, version):
    assert (first, second, version) == (*INSTALLERS, JQ)
    return installed


@then(
    parsers.parse(
        'an interactive shell of {user} looks for tools first in the mise tools of {first:w}, then of {second:w}'
    )
)
def shims_first(core, user, first, second):
    # Interactive, since that is where start-up files could reorder PATH.
    path = core.out(*SHELLS[user], 'bash -ic "echo \\$PATH" 2>/dev/null')
    assert path.split(':')[:2] == [f'{home(core, owner)}/.local/share/mise/shims' for owner in (first, second)]


@then("tools installed by mise are not on sudo's PATH")
def sudo_path(core):
    path = core.out(*SHELLS['dev'], 'sudo -n sh -c "echo \\$PATH"')
    assert path and 'mise' not in path, path


@then(parsers.parse('{user} gets jq {version} inside the checkout'))
def inside(core, user, version):
    assert core.out(*SHELLS[user], f'cd {CHECKOUTS[user]} && jq --version') == f'jq-{version}'


@then(parsers.parse("{user} gets the image's jq, not {version}, outside it"))
def outside(core, user, version):
    # sudo's PATH holds no mise tools, so its jq is the image's.
    images_own = core.out(*SHELLS['dev'], 'cd / && sudo -n jq --version')
    assert core.out(*SHELLS[user], 'cd / && jq --version') == images_own != f'jq-{version}'


@then(parsers.parse('the jq {version} of {user:w} is in the home of {owner:w}'))
def installed_in(core, version, user, owner):
    where = core.out(*SHELLS[user], f'cd {CHECKOUTS[user]} && mise where jq')
    assert where == f'{home(core, owner)}/.local/share/mise/installs/jq/{version}'


@then(parsers.parse('nothing in the home of {owner:w} belongs to {user:w}'))
def undisturbed_home(core, owner, user):
    assert core.out('find', home(core, owner), '-user', user) == ''
