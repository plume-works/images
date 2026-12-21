# Every edge keeps a commit tag, and untagged images are deleted

Each time `edge` moves, the images it moves to are also tagged `edge-<commit>` with the full SHA of the `main`
commit they were built from, and that tag is never removed. Anything a user may have pinned is therefore always
tagged, so the daily cleanup deletes every untagged image once it is old enough that no CI run can still be
publishing it. That covers the images a deleted `pr-N` tag left behind, those of failed runs, and superseded
build caches.

## Considered Options

- Keeping every untagged image. A replaced `edge` that someone pinned looked the same as anything else
  untagged, so nothing untagged could be deleted, and every `pr-N` tag the cleanup removed left its images
  behind.
- Deleting only what a deleted `pr-N` tag left behind. The cleanup would have to work out which untagged
  images belonged to that tag, and failed runs would still leave theirs forever.
- Deleting a replaced `edge` once Renovate has moved every repository past it. Nothing here knows every
  repository that pins an image.

## Consequences

- Tags pile up, one per image for each publish from `main`, for as long as the images exist.
- Every `edge` published from `main`, including those before this decision, carries its `edge-<sha>` tag.
- A commit's `edge-<sha>` tag is set once: rebuilding a commit that already has it leaves that tag on the original
  images, and if `edge` moves to that commit it names those same images.
- `edge` only moves forward: publishing an older commit after a newer one adds its `edge-<sha>` but leaves `edge`.
