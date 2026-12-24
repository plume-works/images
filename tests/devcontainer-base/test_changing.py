from pytest_bdd import given, parsers, scenarios, then, when

scenarios('changing.feature')


@given(
    parsers.parse('it was opened asking for jq {version}, then its dev container was stopped'),
    target_fixture='first_container',
)
def opened_and_stopped(repo, version):
    repo.ask_for_jq(version)
    repo.up()
    assert repo.out('jq', '--version') == f'jq-{version}'
    repo.container.stop()
    return repo.container.name


@given("it was opened and a file written to the user's home")
def file_at_home(repo):
    repo.up()
    repo.run('bash', '-c', 'echo survives > ~/marker')


@given(parsers.parse('it adds the devcontainer Feature {feature}'))
def with_feature(repo, feature):
    repo.configure(features={feature: {}})


@when('it is opened')
def opened(repo):
    repo.up()


@when(parsers.parse('its mise.toml asks for jq {version} instead and it is opened again'))
def opened_again(repo, version):
    repo.ask_for_jq(version)
    repo.up()


@when('its dev container is rebuilt')
def rebuilt(repo):
    before = repo.container.name
    repo.rebuild()
    assert repo.container.name != before


@then('it has the same dev container')
def same_container(repo, first_container):
    assert repo.container.name == first_container


@then('the file is still there')
def file_kept(repo):
    assert repo.out('cat', '/home/dev/marker') == 'survives'


@then(parsers.parse('the devcontainer Feature {feature} is applied'))
def feature_applied(repo, feature):
    assert feature in repo.container.inspect('{{index .Config.Labels "devcontainer.metadata"}}')
