import pytest
from pytest_bdd import given, parsers, scenarios, then
from support import SHELLS, SHIMS, container

scenarios('mise.feature')

# Unpinned by Renovate: it only has to differ from the image's own jq. The [env] entry makes the file one mise runs
# only once trusted, as plain [tools] pins are not.
MISE_TOML = '[env]\nIMAGE_TEST = "1"\n[tools]\njq = "1.7.1"\n'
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
            made.run(*SHELLS[user], f'mkdir {CHECKOUTS[user]} && cat >{CHECKOUTS[user]}/mise.toml', input=MISE_TOML)
            made.run(*SHELLS[user], f'cd {CHECKOUTS[user]} && mise install -q')
        yield made


@given(
    'dev and root have each installed the tools of a checkout, with no terminal to answer questions',
    target_fixture='core',
)
def checkouts(installed):
    return installed


@then(parsers.parse("an interactive shell of {user} looks for tools in dev's, then root's, mise tools first"))
def shims_first(core, user):
    # Interactive, since that is where start-up files could reorder PATH.
    path = core.out(*SHELLS[user], 'bash -ic "echo \\$PATH" 2>/dev/null')
    assert path.startswith(f'{SHIMS}:/root/.local/share/mise/shims:'), path


@then("tools installed by mise are not on sudo's PATH")
def sudo_path(core):
    path = core.out(*SHELLS['dev'], 'sudo -n sh -c "echo \\$PATH"')
    assert path and 'mise' not in path, path


@then(parsers.parse("{user} gets the repository's tools inside the checkout"))
def inside(core, user):
    assert core.out(*SHELLS[user], f'cd {CHECKOUTS[user]} && jq --version') == 'jq-1.7.1'


@then(parsers.parse("{user} gets the image's tools outside it"))
def outside(core, user):
    assert core.out(*SHELLS[user], 'cd / && jq --version') == core.out('/usr/bin/env', '-C', '/', 'jq', '--version')
    assert core.out(*SHELLS[user], 'cd / && jq --version') != 'jq-1.7.1'


@then("root's tools are in root's own home")
def roots_home(core):
    assert core.ok('test', '-d', '/root/.local/share/mise/installs/jq/1.7.1')


@then("nothing in dev's home belongs to root")
def devs_home(core):
    assert core.out('find', '/home/dev', '-user', 'root') == ''
