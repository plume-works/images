import json

from pytest_bdd import given, scenarios, then
from support import assert_runs_hello_world, sh

scenarios('opening.feature')

EXTENSION = 'anthropic.claude-code'


@given('the image has been built', target_fixture='metadata')
def image_metadata(ref):
    label = '{{index .Config.Labels "devcontainer.metadata"}}'
    return json.loads(sh('docker', 'image', 'inspect', '-f', label, ref).stdout)


@then(
    'its metadata asks for exactly the remote user, the Claude Code extension, its own entrypoint and '
    "the repository's tools"
)
def exact_metadata(metadata):
    assert metadata == [
        {
            'remoteUser': 'dev',
            'overrideCommand': False,
            'onCreateCommand': 'mise install',
            'postStartCommand': 'mise install',
            'customizations': {'vscode': {'extensions': [EXTENSION]}},
        }
    ]


@then('its merged configuration installs the Claude Code extension')
def merged_extension(repo):
    vscode = repo.read_configuration()['mergedConfiguration']['customizations']['vscode']
    assert any(EXTENSION in part.get('extensions', ()) for part in vscode), vscode


@then('commands run as dev')
def remote_user(repo):
    assert repo.out('id', '-un') == 'dev'


@then("its own tools take precedence over the image's")
def own_tools(repo):
    assert repo.out('jq', '--version') == 'jq-1.7.1'


@then('Claude Code prefers HTTPS for plugins')
def plugins_over_https(repo):
    assert repo.out('printenv', 'CLAUDE_CODE_PLUGIN_PREFER_HTTPS') == '1'


@then('the dev container runs a container to completion')
def runs_container(repo):
    assert_runs_hello_world(repo.out)
