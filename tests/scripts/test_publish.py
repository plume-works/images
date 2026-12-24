import json
import os
import subprocess
from unittest import mock

import publish
import pytest
from publish import Refused, plan

IMAGES = ['core', 'core-systemd', 'coder-template', 'devcontainer-base']
ORDER = ['X', 'A', 'B']  # main's commits, oldest first


def newer_or_same(old, new):
    return ORDER.index(new) >= ORDER.index(old)


def build(name):
    return {i: {f'{i}-{name}'} for i in IMAGES}


def published(build_children, images):
    return {i: (f'sha256:{i}', build_children[i]) if i in images else None for i in IMAGES}


def plan_a(published_, this_build, edges):
    return plan(IMAGES, 'A', published_, this_build, edges, newer_or_same)


def test_new_commit_tags_every_image_commit_tag_first():
    steps = plan_a(published(build('1'), []), build('1'), dict.fromkeys(IMAGES, 'X'))
    assert steps == [(i, None, ['edge-A', 'edge']) for i in IMAGES]


def test_rebuild_of_published_commit_moves_no_commit_tag():
    steps = plan_a(published(build('1'), IMAGES), build('2'), dict.fromkeys(IMAGES, 'A'))
    assert steps == [(i, f'sha256:{i}', ['edge']) for i in IMAGES]


def test_edge_that_failed_after_its_commit_tag_is_redone():
    edges = dict.fromkeys(IMAGES, 'A') | {'devcontainer-base': 'X'}
    steps = plan_a(published(build('1'), IMAGES), build('1'), edges)
    assert ('devcontainer-base', 'sha256:devcontainer-base', ['edge']) in steps


def test_partial_set_from_this_build_is_finished():
    steps = plan_a(published(build('1'), ['core']), build('1'), {'core': 'A'} | dict.fromkeys(IMAGES[1:], 'X'))
    assert steps[0] == ('core', 'sha256:core', ['edge'])
    assert steps[1:] == [(i, None, ['edge-A', 'edge']) for i in IMAGES[1:]]


def test_partial_set_from_another_build_is_refused():
    with pytest.raises(Refused):
        plan_a(published(build('1'), ['core']), build('2'), dict.fromkeys(IMAGES, 'X'))


def test_edge_moves_for_no_image_when_any_image_has_a_newer_edge():
    edges = {'core': 'B'} | dict.fromkeys(IMAGES[1:], 'X')
    steps = plan_a(published(build('1'), []), build('1'), edges)
    assert steps == [(i, None, ['edge-A']) for i in IMAGES]


def test_first_publish_ever_moves_edge():
    steps = plan_a(published(build('1'), []), build('1'), dict.fromkeys(IMAGES))
    assert steps == [(i, None, ['edge-A', 'edge']) for i in IMAGES]


def test_partial_set_finished_without_moving_edge_when_an_edge_is_newer():
    edges = {'core': 'B'} | dict.fromkeys(IMAGES[1:], 'X')
    steps = plan_a(published(build('1'), ['core']), build('1'), edges)
    assert steps == [(i, None, ['edge-A']) for i in IMAGES[1:]]


def test_all_published_and_an_edge_newer_does_nothing():
    edges = {'core': 'B'} | dict.fromkeys(IMAGES[1:], 'A')
    assert plan_a(published(build('1'), IMAGES), build('2'), edges) == []


def test_missing_edge_does_not_override_a_newer_edge():
    edges = {'core': None} | dict.fromkeys(IMAGES[1:], 'B')
    steps = plan_a(published(build('1'), []), build('1'), edges)
    assert steps == [(i, None, ['edge-A']) for i in IMAGES]


def inspect_returns(returncode, stdout='', stderr=''):
    return mock.patch.object(
        publish.subprocess, 'run', return_value=subprocess.CompletedProcess([], returncode, stdout, stderr)
    )


def test_not_found_is_absent():
    with inspect_returns(1, stderr='ERROR: ghcr.io/o/core:edge-A: not found\n'):
        assert publish.index('ghcr.io/o/core:edge-A') is None
        assert publish.built_from('ghcr.io/o/core:edge') is None


def test_any_other_error_raises():
    for stderr in ('ERROR: failed to do request: i/o timeout', 'ERROR: unexpected status: 429 Too Many Requests'):
        with inspect_returns(1, stderr=stderr), pytest.raises(RuntimeError):
            publish.index('ghcr.io/o/core:edge-A')


def test_index_gives_digest_and_children():
    manifest = {'digest': 'sha256:i', 'manifests': [{'digest': 'sha256:a'}, {'digest': 'sha256:b'}]}
    with inspect_returns(0, stdout=json.dumps(manifest)):
        assert publish.index('ghcr.io/o/core:edge-A') == ('sha256:i', {'sha256:a', 'sha256:b'})


def test_built_from_reads_one_commit_from_provenance():
    def provenance(*commits):
        return json.dumps(
            {
                f'linux/{n}': {'SLSA': {'runDetails': {'metadata': {'buildkit_metadata': {'vcs': {'revision': c}}}}}}
                for n, c in enumerate(commits)
            }
        )

    with inspect_returns(0, stdout=provenance('A', 'A')):
        assert publish.built_from('ghcr.io/o/core:edge') == 'A'
    with inspect_returns(0, stdout=provenance('A', 'B')), pytest.raises(RuntimeError):
        publish.built_from('ghcr.io/o/core:edge')


def test_asks_whether_the_new_commit_is_ahead_of_the_old():
    for status, expected in (('ahead', True), ('identical', True), ('behind', False), ('diverged', False)):
        with (
            mock.patch.dict(os.environ, {'GITHUB_REPOSITORY': 'o/r'}),
            mock.patch.object(publish, 'run', return_value=f'{status}\n') as run,
        ):
            assert publish.is_newer_or_same('OLD', 'NEW') is expected
            assert run.call_args.args[:3] == ('gh', 'api', 'repos/o/r/compare/OLD...NEW')


def test_finishes_a_partial_set_from_existing_index_and_this_build(tmp_path):
    R = 'ghcr.io/o'
    children = {'amd64': {'core': 'c1', 'core-systemd': 's1'}, 'arm64': {'core': 'c2', 'core-systemd': 's2'}}

    def index(ref):
        if ref == f'{R}/core:edge-A':
            return ('sha256:core-A', {'c1-image', 'c2-image'})
        if ref.endswith(':edge-A'):
            return None
        digest = ref.split('@')[1]
        return (digest, {f'{digest}-image'})

    def run(*cmd):
        if cmd[0] == '.github/scripts/images.sh':
            return 'core\ncore-systemd\n'
        if cmd[0] == 'gh':
            return 'ahead\n'
        created.append(cmd[4:])
        return ''

    created = []
    (tmp_path / 'digests').mkdir()
    for arch, digests in children.items():
        (tmp_path / 'digests' / f'{arch}.json').write_text(json.dumps(digests))
    env = {'REGISTRY': R, 'RUNNER_TEMP': str(tmp_path), 'GITHUB_REPOSITORY': 'o/r'}
    with (
        mock.patch.dict(os.environ, env),
        mock.patch.object(publish, 'run', side_effect=run),
        mock.patch.object(publish, 'index', side_effect=index),
        mock.patch.object(publish, 'built_from', return_value='X'),
    ):
        assert publish.main(['edge', 'A']) == 0
    assert created == [
        ('-t', f'{R}/core:edge', f'{R}/core@sha256:core-A'),
        (
            '-t',
            f'{R}/core-systemd:edge-A',
            '-t',
            f'{R}/core-systemd:edge',
            f'{R}/core-systemd@s1',
            f'{R}/core-systemd@s2',
        ),
    ]
