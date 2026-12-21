#!/usr/bin/env python3
"""Tag each image's two architecture digests, pushed by the build jobs, as one multi-platform index.

usage: publish.py pr-N           tag a pull request's images pr-N
       publish.py edge COMMIT    tag main's images edge-COMMIT, and edge unless it already names a newer commit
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


def tags_for(ref_base, tag, commit):
    """The tags to create, or [] when this commit is already published."""
    if commit is None:
        return [tag]
    commit_tag = f'edge-{commit}'
    if inspect(f'{ref_base}:{commit_tag}', '--raw') is not None:
        print(f'{ref_base}: {commit_tag} is already published, left as it is')
        return []
    # Decided per image, so re-running a publish that failed partway finishes it; edge only moves forward, so
    # a re-run after a newer commit published cannot move some images' edge back.
    current = built_from(f'{ref_base}:{tag}')
    if current is None or is_newer_or_same(current, commit):
        return [tag, commit_tag]
    print(f'{ref_base}: {tag} is already at newer commit {current}, so only {commit_tag} is added')
    return [commit_tag]


def publish(image, registry, digests, tag, commit):
    ref_base = f'{registry}/{image}'
    tags = tags_for(ref_base, tag, commit)
    if not tags:
        return
    sources = [f'{ref_base}@{digests[arch][image]}' for arch in ARCHES]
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
    digests = {}
    for arch in ARCHES:
        with open(os.path.join(os.environ['RUNNER_TEMP'], 'digests', f'{arch}.json')) as f:
            digests[arch] = json.load(f)
    failed = 0
    for image in run('.github/scripts/images.sh').split():
        try:
            publish(image, registry, digests, tag, commit)
        except (RuntimeError, KeyError, ValueError) as e:
            print(f'ERROR: could not publish {image}: {e}', file=sys.stderr)
            failed += 1
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
