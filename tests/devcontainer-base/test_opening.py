import json

from pytest_bdd import given, parsers, scenarios, then
from support import assert_runs_hello_world, sh

scenarios('opening.feature')


@given('the image has been built', target_fixture='metadata')
def image_metadata(ref):
    label = '{{index .Config.Labels "devcontainer.metadata"}}'
    return json.loads(sh('docker', 'image', 'inspect', '-f', label, ref).stdout)


@then('its devcontainer metadata is exactly')
def exact_metadata(metadata, docstring):
    assert metadata == json.loads(docstring)


@then(parsers.parse('its merged configuration lists the extension {extension}'))
def merged_extension(repo, extension):
    vscode = repo.read_configuration()['mergedConfiguration']['customizations']['vscode']
    assert any(extension in part.get('extensions', ()) for part in vscode), vscode


@then(parsers.parse('commands run as {user}'))
def remote_user(repo, user):
    assert repo.out('id', '-un') == user


@then(parsers.parse('{variable} is set to {value}'))
def variable_set(repo, variable, value):
    assert repo.out('printenv', variable) == value


@then('the dev container runs a container to completion')
def runs_container(repo):
    assert_runs_hello_world(repo.out)
