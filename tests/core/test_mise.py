import pytest
from pytest_bdd import given, parsers, scenarios, then
from support import SHELLS, container, mise_toml

scenarios('mise.feature')

JQ = '1.7.1'
CHECKOUTS = {
    'dev': '/tmp/checkout-dev',
    'root': '/tmp/checkout-root',
    'a fresh login of dev': '/tmp/checkout-dev',
}


@pytest.fixture(scope='module')
def installed(ref):
    with container(ref, command=('sleep', 'infinity')) as made:
        made.start()
        for user in ('dev', 'root'):
            made.run(*SHELLS[user], f'mkdir {CHECKOUTS[user]} && cat >{CHECKOUTS[user]}/mise.toml', input=mise_toml(JQ))
            made.run(*SHELLS[user], f'cd {CHECKOUTS[user]} && mise install -q')
        yield made


@given(
    parsers.parse(
        "dev and root have each installed jq {version} from a checkout's mise.toml, with no terminal to answer questions"
    ),
    target_fixture='core',
)
def checkouts(installed, version):
    assert version == JQ
    return installed


@then(
    parsers.parse(
        'an interactive shell of {user} looks for tools first in the mise tools of {first:w}, then of {second:w}'
    )
)
def shims_first(core, user, first, second):
    # Interactive, since that is where start-up files could reorder PATH.
    path = core.out(*SHELLS[user], 'bash -ic "echo \\$PATH" 2>/dev/null')
    homes = [core.out('getent', 'passwd', owner).split(':')[5] for owner in (first, second)]
    assert path.split(':')[:2] == [f'{home}/.local/share/mise/shims' for home in homes]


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


@then(parsers.parse("root's jq {version} is in root's own home"))
def roots_home(core, version):
    assert core.ok('test', '-d', f'/root/.local/share/mise/installs/jq/{version}')


@then("nothing in dev's home belongs to root")
def devs_home(core):
    assert core.out('find', '/home/dev', '-user', 'root') == ''
