#!/usr/bin/env python3
"""Tag each image's two architecture digests, pushed by the build jobs, as one multi-platform index.

usage: publish.py pr-N           tag a pull request's images pr-N
       publish.py edge COMMIT    tag main's images edge-COMMIT, and edge unless it already names a newer commit

Images are tagged parent first and the run stops at the first failure, unlike this repo's other scripts: an
image published on top of a parent that was not would not be built on the parent its tag names.
"""

import json
import os
import subprocess
import sys

ARCHES = ('amd64', 'arm64')


def run(*cmd):
    result = subprocess.run(cmd, check=False, capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError(f'{" ".join(cmd)}: {result.stderr.strip()}')
    return result.stdout


def inspect(ref, *args):
    """imagetools inspect output, or None when ref does not exist. Any other error raises: guessing "absent"
    would move an edge-<sha> tag and leave the index users pinned untagged, for the cleanup to delete."""
    result = subprocess.run(
        ['docker', 'buildx', 'imagetools', 'inspect', ref, *args], check=False, capture_output=True, text=True
    )
    if result.returncode == 0:
        return result.stdout
    if result.stderr.strip().endswith(': not found'):
        return None
    raise RuntimeError(f'could not inspect {ref}: {result.stderr.strip()}')


def children(ref):
    """The manifests the index at ref lists, or None when ref does not exist."""
    out = inspect(ref, '--raw')
    return None if out is None else {m['digest'] for m in json.loads(out)['manifests']}


def built_from(ref):
    """The commit the images at ref were built from, or None when ref does not exist."""
    out = inspect(ref, '--format', '{{json .Provenance}}')
    if out is None:
        return None
    commits = {
        p['SLSA']['runDetails']['metadata']['buildkit_metadata']['vcs']['revision'] for p in json.loads(out).values()
    }
    if len(commits) != 1:
        raise RuntimeError(f'{ref} was built from {len(commits)} commits, expected one')
    return commits.pop()


def is_newer_or_same(old, new):
    repo = os.environ['GITHUB_REPOSITORY']
    status = run('gh', 'api', f'repos/{repo}/compare/{old}...{new}', '--jq', '.status').strip()
    return status in ('ahead', 'identical')


def create(ref_base, sources, tags):
    # The commit tag goes first: tags are pushed one by one, and an edge left without its edge-<sha> would be
    # untagged, and deleted, once edge moves on.
    run('docker', 'buildx', 'imagetools', 'create', *[a for t in tags for a in ('-t', f'{ref_base}:{t}')], *sources)
    print(f'{ref_base}: tagged {", ".join(tags)}')


def edge_tags(ref_base, commit):
    """edge-<commit>, plus edge unless edge already names a newer commit: a re-run of an older publish must
    not move edge back."""
    commit_tag = f'edge-{commit}'
    current = built_from(f'{ref_base}:edge')
    if current is None or is_newer_or_same(current, commit):
        return [commit_tag, 'edge']
    print(f'{ref_base}: edge is already at newer commit {current}, so only {commit_tag} is added')
    return [commit_tag]


def unpublished(registry, images, sources, commit):
    """The images still to publish for commit, decided for the whole set. A commit already published stays as
    it is: a rebuild has new digests, and moving edge-<sha> would leave the index users pinned untagged, for
    the cleanup to delete."""
    published = {i: children(f'{registry}/{i}:edge-{commit}') for i in images}
    todo = [i for i in images if published[i] is None]
    if not todo:
        print(f'every image already has edge-{commit}, left as it is')
        return []
    for image in images:
        # Finishing a set that another build started would put children on a parent their tag does not name.
        if published[image] is not None and published[image] != set().union(*map(children, sources[image])):
            raise RuntimeError(
                f'{image}:edge-{commit} came from another build of this commit, and {", ".join(todo)} still '
                'lack theirs; re-run only the failed publish job, or publish a newer commit'
            )
    return todo


def main(argv):
    if len(argv) == 1 and argv[0].startswith('pr-'):
        tag, commit = argv[0], None
    elif len(argv) == 2 and argv[0] == 'edge':
        tag, commit = argv
    else:
        print(__doc__, file=sys.stderr)
        return 2
    registry = os.environ['REGISTRY']
    try:
        digests = {}
        for arch in ARCHES:
            with open(os.path.join(os.environ['RUNNER_TEMP'], 'digests', f'{arch}.json')) as f:
                digests[arch] = json.load(f)
        images = run('.github/scripts/images.sh').split()
        sources = {i: [f'{registry}/{i}@{digests[arch][i]}' for arch in ARCHES] for i in images}
        todo = images if commit is None else unpublished(registry, images, sources, commit)
        for image in todo:
            ref_base = f'{registry}/{image}'
            create(ref_base, sources[image], [tag] if commit is None else edge_tags(ref_base, commit))
    except (OSError, RuntimeError, KeyError, ValueError) as e:
        print(f'ERROR: could not publish: {e}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
