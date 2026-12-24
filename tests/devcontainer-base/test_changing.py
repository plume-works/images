from pytest_bdd import given, scenarios, then, when

scenarios('changing.feature')


@given('it was opened, its tools changed and its dev container stopped', target_fixture='first_container')
def changed_tools(repo):
    repo.pin_jq('1.7.1')
    repo.up()
    repo.pin_jq('1.8.0')
    repo.container.stop()
    return repo.container.name


@given("it was opened and a file written to the user's home")
def file_at_home(repo):
    repo.up()
    repo.run('bash', '-c', 'echo survives > ~/marker')


@given('it adds a devcontainer Feature')
def with_feature(repo):
    repo.configure(features={'ghcr.io/devcontainers/features/github-cli:1': {}})


@when('it is opened')
@when('it is opened again')
def opened(repo):
    repo.up()


@when('its dev container is rebuilt')
def rebuilt(repo):
    before = repo.container.name
    repo.rebuild()
    assert repo.container.name != before


@then('its dev container is the same one, with the changed tools')
def tools_changed(repo, first_container):
    assert repo.container.name == first_container
    assert repo.out('jq', '--version') == 'jq-1.8.0'


@then('the file is still there')
def file_kept(repo):
    assert repo.out('cat', '/home/dev/marker') == 'survives'


@then('the Feature is applied')
def feature_applied(repo):
    assert 'github-cli' in repo.container.inspect('{{index .Config.Labels "devcontainer.metadata"}}')
