#!/usr/bin/env python3
"""Tag each image's two architecture digests, pushed by the build jobs, as one multi-platform index.

usage: publish.py pr-N           tag a pull request's images pr-N
       publish.py edge COMMIT    tag main's images edge-COMMIT, and move edge to them unless edge is newer

Images are tagged parent first and the run stops at the first failure, unlike this repo's other scripts: an
image published on top of a parent that was not would not be built on the parent its tag names.
"""

import json
import os
import subprocess
import sys

ARCHES = ('amd64', 'arm64')


class Refused(Exception):
    pass


def plan(images, commit, published, this_build, edge_commits, is_newer_or_same):
    """Decide, for the whole set, what to tag for a publish of commit from main.

    published[image]: (digest, children) of the image's edge-<commit> index, or None.
    this_build[image]: the children this run's index would list.
    edge_commits[image]: the commit the image's edge was built from, or None.
    Returns [(image, digest of the existing index to copy or None for this build, tags)], parent first.
    """
    missing = [i for i in images if published[i] is None]
    for image in images:
        # A commit published once stays as it is: a rebuild has new digests, and moving edge-<sha> would leave
        # the index users pinned untagged, for the cleanup to delete. Finishing a set another build started
        # would put children on a parent their tag does not name.
        if missing and published[image] is not None and published[image][1] != this_build[image]:
            raise Refused(
                f'{image}:edge-{commit} came from another build of this commit, and {", ".join(missing)} still '
                'lack theirs; re-run only the failed publish job, or publish a newer commit'
            )
    # Decided for the set, so edge moves for every image or for none.
    move_edge = all(c is None or is_newer_or_same(c, commit) for c in edge_commits.values())
    steps = []
    for image in images:
        tags = [] if published[image] else [f'edge-{commit}']
        if move_edge:
            # After the commit tag: tags are pushed one by one, and an edge left without its edge-<sha> would be
            # untagged, and deleted, once edge moves on. An edge whose push failed is redone by a re-run of
            # the publish job.
            tags.append('edge')
        if tags:
            steps.append((image, published[image][0] if published[image] else None, tags))
    return steps


def run(*cmd):
    result = subprocess.run(cmd, check=False, capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError(f'{" ".join(cmd)}: {result.stderr.strip()}')
    return result.stdout


def inspect(ref, fmt):
    """imagetools inspect output, or None when ref does not exist. Any other error raises: guessing "absent"
    would move an edge-<sha> tag and leave the index users pinned untagged, for the cleanup to delete."""
    result = subprocess.run(
        ['docker', 'buildx', 'imagetools', 'inspect', ref, '--format', fmt], check=False, capture_output=True, text=True
    )
    if result.returncode == 0:
        return json.loads(result.stdout)
    if result.stderr.strip().endswith(': not found'):
        return None
    raise RuntimeError(f'could not inspect {ref}: {result.stderr.strip()}')


def index(ref):
    """(digest, children) of the index at ref, or None when ref does not exist."""
    manifest = inspect(ref, '{{json .Manifest}}')
    return None if manifest is None else (manifest['digest'], {m['digest'] for m in manifest['manifests']})


def built_from(ref):
    """The commit the images at ref were built from, or None when ref does not exist."""
    provenance = inspect(ref, '{{json .Provenance}}')
    if provenance is None:
        return None
    commits = {p['SLSA']['runDetails']['metadata']['buildkit_metadata']['vcs']['revision'] for p in provenance.values()}
    if len(commits) != 1:
        raise RuntimeError(f'{ref} was built from {len(commits)} commits, expected one')
    return commits.pop()


def is_newer_or_same(old, new):
    repo = os.environ['GITHUB_REPOSITORY']
    status = run('gh', 'api', f'repos/{repo}/compare/{old}...{new}', '--jq', '.status').strip()
    return status in ('ahead', 'identical')


def create(ref_base, sources, tags):
    run('docker', 'buildx', 'imagetools', 'create', *[a for t in tags for a in ('-t', f'{ref_base}:{t}')], *sources)
    print(f'{ref_base}: tagged {", ".join(tags)}')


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
        if commit is None:
            steps = [(i, None, [tag]) for i in images]
        else:
            steps = plan(
                images,
                commit,
                {i: index(f'{registry}/{i}:edge-{commit}') for i in images},
                {i: set().union(*(index(s)[1] for s in sources[i])) for i in images},
                {i: built_from(f'{registry}/{i}:edge') for i in images},
                is_newer_or_same,
            )
            if not steps:
                print(f'every image already has edge-{commit}, and edge is not moving; nothing to do')
        for image, existing, tags in steps:
            # Copying an existing index keeps its digest, so edge lands on exactly what edge-<sha> names.
            create(f'{registry}/{image}', [f'{registry}/{image}@{existing}'] if existing else sources[image], tags)
    except (OSError, RuntimeError, Refused, KeyError, ValueError) as e:
        print(f'ERROR: could not publish: {e}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
