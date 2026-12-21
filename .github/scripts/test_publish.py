import json
import os
import subprocess
import tempfile
import unittest
from unittest import mock

import publish
from publish import Refused, plan

IMAGES = ['core', 'core-systemd', 'coder-template', 'devcontainer-base']
ORDER = ['X', 'A', 'B']  # main's commits, oldest first


def newer_or_same(old, new):
    return ORDER.index(new) >= ORDER.index(old)


def build(name):
    return {i: {f'{i}-{name}'} for i in IMAGES}


def published(build_children, images):
    return {i: (f'sha256:{i}', build_children[i]) if i in images else None for i in IMAGES}


class PlanTest(unittest.TestCase):
    def plan(self, published_, this_build, edges):
        return plan(IMAGES, 'A', published_, this_build, edges, newer_or_same)

    def test_new_commit_tags_every_image_commit_tag_first(self):
        steps = self.plan(published(build('1'), []), build('1'), dict.fromkeys(IMAGES, 'X'))
        self.assertEqual(steps, [(i, None, ['edge-A', 'edge']) for i in IMAGES])

    def test_rebuild_of_published_commit_moves_no_commit_tag(self):
        steps = self.plan(published(build('1'), IMAGES), build('2'), dict.fromkeys(IMAGES, 'A'))
        self.assertEqual(steps, [(i, f'sha256:{i}', ['edge']) for i in IMAGES])

    def test_edge_that_failed_after_its_commit_tag_is_redone(self):
        edges = dict.fromkeys(IMAGES, 'A') | {'devcontainer-base': 'X'}
        steps = self.plan(published(build('1'), IMAGES), build('1'), edges)
        self.assertIn(('devcontainer-base', 'sha256:devcontainer-base', ['edge']), steps)

    def test_partial_set_from_this_build_is_finished(self):
        steps = self.plan(published(build('1'), ['core']), build('1'), {'core': 'A'} | dict.fromkeys(IMAGES[1:], 'X'))
        self.assertEqual(steps[0], ('core', 'sha256:core', ['edge']))
        self.assertEqual(steps[1:], [(i, None, ['edge-A', 'edge']) for i in IMAGES[1:]])

    def test_partial_set_from_another_build_is_refused(self):
        with self.assertRaises(Refused):
            self.plan(published(build('1'), ['core']), build('2'), dict.fromkeys(IMAGES, 'X'))

    def test_edge_moves_for_no_image_when_any_image_has_a_newer_edge(self):
        edges = {'core': 'B'} | dict.fromkeys(IMAGES[1:], 'X')
        steps = self.plan(published(build('1'), []), build('1'), edges)
        self.assertEqual(steps, [(i, None, ['edge-A']) for i in IMAGES])

    def test_first_publish_ever_moves_edge(self):
        steps = self.plan(published(build('1'), []), build('1'), dict.fromkeys(IMAGES))
        self.assertEqual(steps, [(i, None, ['edge-A', 'edge']) for i in IMAGES])

    def test_partial_set_finished_without_moving_edge_when_an_edge_is_newer(self):
        edges = {'core': 'B'} | dict.fromkeys(IMAGES[1:], 'X')
        steps = self.plan(published(build('1'), ['core']), build('1'), edges)
        self.assertEqual(steps, [(i, None, ['edge-A']) for i in IMAGES[1:]])

    def test_all_published_and_an_edge_newer_does_nothing(self):
        edges = {'core': 'B'} | dict.fromkeys(IMAGES[1:], 'A')
        self.assertEqual(self.plan(published(build('1'), IMAGES), build('2'), edges), [])

    def test_missing_edge_does_not_override_a_newer_edge(self):
        edges = {'core': None} | dict.fromkeys(IMAGES[1:], 'B')
        steps = self.plan(published(build('1'), []), build('1'), edges)
        self.assertEqual(steps, [(i, None, ['edge-A']) for i in IMAGES])


def inspect_returns(returncode, stdout='', stderr=''):
    return mock.patch.object(
        publish.subprocess, 'run', return_value=subprocess.CompletedProcess([], returncode, stdout, stderr)
    )


class InspectTest(unittest.TestCase):
    def test_not_found_is_absent(self):
        with inspect_returns(1, stderr='ERROR: ghcr.io/o/core:edge-A: not found\n'):
            self.assertIsNone(publish.index('ghcr.io/o/core:edge-A'))
            self.assertIsNone(publish.built_from('ghcr.io/o/core:edge'))

    def test_any_other_error_raises(self):
        for stderr in ('ERROR: failed to do request: i/o timeout', 'ERROR: unexpected status: 429 Too Many Requests'):
            with inspect_returns(1, stderr=stderr), self.assertRaises(RuntimeError):
                publish.index('ghcr.io/o/core:edge-A')

    def test_index_gives_digest_and_children(self):
        manifest = {'digest': 'sha256:i', 'manifests': [{'digest': 'sha256:a'}, {'digest': 'sha256:b'}]}
        with inspect_returns(0, stdout=json.dumps(manifest)):
            self.assertEqual(publish.index('ghcr.io/o/core:edge-A'), ('sha256:i', {'sha256:a', 'sha256:b'}))

    def test_built_from_reads_one_commit_from_provenance(self):
        def provenance(*commits):
            return json.dumps(
                {
                    f'linux/{n}': {
                        'SLSA': {'runDetails': {'metadata': {'buildkit_metadata': {'vcs': {'revision': c}}}}}
                    }
                    for n, c in enumerate(commits)
                }
            )

        with inspect_returns(0, stdout=provenance('A', 'A')):
            self.assertEqual(publish.built_from('ghcr.io/o/core:edge'), 'A')
        with inspect_returns(0, stdout=provenance('A', 'B')), self.assertRaises(RuntimeError):
            publish.built_from('ghcr.io/o/core:edge')


class CompareTest(unittest.TestCase):
    def test_asks_whether_the_new_commit_is_ahead_of_the_old(self):
        for status, expected in (('ahead', True), ('identical', True), ('behind', False), ('diverged', False)):
            with (
                mock.patch.dict(os.environ, {'GITHUB_REPOSITORY': 'o/r'}),
                mock.patch.object(publish, 'run', return_value=f'{status}\n') as run,
            ):
                self.assertIs(publish.is_newer_or_same('OLD', 'NEW'), expected)
                self.assertEqual(run.call_args.args[:3], ('gh', 'api', 'repos/o/r/compare/OLD...NEW'))


class MainTest(unittest.TestCase):
    def test_finishes_a_partial_set_from_existing_index_and_this_build(self):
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
        with tempfile.TemporaryDirectory() as tmp:
            os.mkdir(os.path.join(tmp, 'digests'))
            for arch, digests in children.items():
                with open(os.path.join(tmp, 'digests', f'{arch}.json'), 'w') as f:
                    json.dump(digests, f)
            env = {'REGISTRY': R, 'RUNNER_TEMP': tmp, 'GITHUB_REPOSITORY': 'o/r'}
            with (
                mock.patch.dict(os.environ, env),
                mock.patch.object(publish, 'run', side_effect=run),
                mock.patch.object(publish, 'index', side_effect=index),
                mock.patch.object(publish, 'built_from', return_value='X'),
            ):
                self.assertEqual(publish.main(['edge', 'A']), 0)
        self.assertEqual(
            created,
            [
                ('-t', f'{R}/core:edge', f'{R}/core@sha256:core-A'),
                (
                    '-t',
                    f'{R}/core-systemd:edge-A',
                    '-t',
                    f'{R}/core-systemd:edge',
                    f'{R}/core-systemd@s1',
                    f'{R}/core-systemd@s2',
                ),
            ],
        )


if __name__ == '__main__':
    unittest.main()
