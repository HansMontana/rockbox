# TagCache update marker

External tools can request a Rockbox database update by creating the file
`/.rockbox/tagcache_update.pending` on the device. Its contents are ignored;
an empty file is sufficient. Finish modifying media before disconnecting the
device. An existing marker represents a pending request, not a count: leaving
it in place coalesces additional requests.

This is a fork-specific interface; standard upstream Rockbox is not expected
to process the marker. Without this interface, use **Settings → General
Settings → Database → Update Now**.

Rockbox checks for the marker when the TagCache thread starts and when a
TagCache scan is started, including when the file tree is restored after USB
use. It queues an update through the same core build path as **Update Now**.
If the queued marker has disappeared before processing, that marker request is
skipped. A manually requested update can also consume an existing marker.

After the build reports success and the commit is not delayed, Rockbox attempts
to remove the marker. Removal acknowledges that narrow condition only: the
deleted-file reference check is attempted before the build, but its result
does not govern marker removal. Absence of the marker is not a general database
health or durability guarantee.

If the build reports failure or the commit is delayed, Rockbox leaves the
marker in place. If removal fails, it remains present as well. A later startup,
scan trigger, or manual update can attempt the update again; there is no
dedicated immediate retry loop. Interrupted TagCache builds also use Rockbox's
existing temporary-database recovery path.

External tools should not modify media while Rockbox is accessing the same
filesystem. A marker is a request, not a lock or a notification for individual
changes.

## Simulator regression check

Build an `ipodmini2g` database tool (`--type=d`) and simulator (`--type=s`) in
separate out-of-tree directories. From the repository root, run:

```sh
python3 .github/scripts/test-tagcache-marker.py \
  build-database/database.ipodmini2g build-simulator/rockboxui
```

Use the actual build directory names. The check needs Python 3 and a simulator
with SDL's dummy video and audio drivers. It creates a synthetic WAV and a
temporary simulator disk, checks that a delayed commit retains the marker,
then restarts without the delay and checks marker removal and the new filename
in the database. It enables TagCache RAM caching; the simulator has no directory
cache, so commits use a temporary allocation instead. This does not test USB
reconnect, physical-device timing, or power-loss durability.
