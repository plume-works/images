import unittest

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


if __name__ == '__main__':
    unittest.main()
