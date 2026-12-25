import time

from pytest_bdd import given, parsers, scenarios, then, when
from support import clean_up

scenarios('docker_cleanup.feature')


AGE_SETTINGS = {
    'stopped container': 'PRUNE_STOPPED_CONTAINERS',
    'anonymous volume': 'PRUNE_ANONYMOUS_VOLUMES',
    'named volume': 'PRUNE_NAMED_VOLUMES',
    'image': 'PRUNE_IMAGES',
    'build cache': 'PRUNE_BUILD_CACHE',
}


def private_cache(system) -> list[str]:
    # Build cache that shares a layer with an image a container uses stays even under an unfiltered prune, so only
    # unshared cache counts.
    template = '{{if not .Shared}}{{.ID}}{{end}}'
    return system.out('docker', 'buildx', 'du', '--format', template).split()


def unused_things(system, anonymous_volume) -> dict[str, bool]:
    """Whether each unused thing is still there."""
    return {
        'stopped container': system.ok('docker', 'inspect', 'stopped'),
        'anonymous volume': system.ok('docker', 'volume', 'inspect', anonymous_volume),
        'named volume': system.ok('docker', 'volume', 'inspect', 'named-volume'),
        'image': system.ok('docker', 'image', 'inspect', 'hello-world'),
        'build cache': bool(private_cache(system)),
    }


@given('its engine holds unused things of every kind, and a running container', target_fixture='anonymous_volume')
def things(system):
    system.run('docker', 'pull', '-q', 'hello-world')
    system.run('docker', 'run', '-d', '--name', 'running', 'busybox', 'sleep', 'infinity')
    system.run('docker', 'run', '--name', 'stopped', '-v', '/data', 'busybox', 'true')
    system.run('docker', 'volume', 'create', 'named-volume')
    system.run('docker', 'build', '-q', '-t', 'built', '-', input='FROM busybox\nRUN echo cache >/cache\n')
    system.run('docker', 'image', 'rm', '-f', 'built')
    volume = system.out('docker', 'inspect', '-f', '{{range .Mounts}}{{.Name}}{{end}}', 'stopped')
    assert all(unused_things(system, volume).values())
    return volume


@given('removing a container fails')
def failing_removal(system):
    # systemd's PATH puts /usr/local/bin before /usr/bin, so this docker shadows the real one in the cleanup.
    wrapper = '#!/bin/sh\n[ "$1" = rm ] && exit 1\nexec /usr/bin/docker "$@"\n'
    system.run('sh', '-c', 'cat >/usr/local/bin/docker && chmod +x /usr/local/bin/docker', input=wrapper)


@when('the Docker cleanup runs as shipped', target_fixture='cleanup')
def cleanup_as_shipped(system):
    return clean_up(system, check=False)


@when(
    parsers.parse('the Docker cleanup runs {seconds:d} seconds later with every age set to "{age}"'),
    target_fixture='cleanup',
)
def cleanup_with_age(system, seconds, age):
    time.sleep(seconds)
    return clean_up(system, age, check=False)


@then("the Docker cleanup's ages are")
def shipped_ages(system, datatable):
    settings = system.out('systemctl', 'show', '-p', 'Environment', '--value', 'docker-prune.service').split()
    ages = {AGE_SETTINGS[kind]: age for kind, age in datatable[1:]}
    assert dict(setting.split('=', 1) for setting in settings) == ages


@then('every unused thing is still there')
def all_kept(system, anonymous_volume, cleanup):
    assert cleanup.returncode == 0, cleanup.stderr
    kept = unused_things(system, anonymous_volume)
    assert all(kept.values()), kept


@then('every unused thing is gone')
def all_gone(system, anonymous_volume, cleanup):
    assert cleanup.returncode == 0, cleanup.stderr
    kept = unused_things(system, anonymous_volume)
    assert not any(kept.values()), kept


@then('the running container and its image are untouched')
def running_untouched(system):
    assert system.out('docker', 'inspect', '-f', '{{.State.Running}}', 'running') == 'true'
    assert system.ok('docker', 'image', 'inspect', 'busybox')


@then('the cleanup reports failure')
def cleanup_failed(cleanup):
    assert cleanup.returncode


@then('the stopped container is still there')
def stopped_kept(system):
    assert system.ok('docker', 'inspect', 'stopped')


@then('the unused named volume, image and build cache are gone')
def others_gone(system, anonymous_volume):
    kept = unused_things(system, anonymous_volume)
    assert not (kept['named volume'] or kept['image'] or kept['build cache']), kept
