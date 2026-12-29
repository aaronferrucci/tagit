# tagit

Copies podcast episodes from rhythmbox, tags them, and syncs them to a garmin watch.

dependencies: python3, id3v2, gio

## Usage

1. Refresh podcasts in rhythmbox, and delete the finished ones.
2. `./do.sh` copies and tags the episodes.
3. Plug in the watch, then `make sync` (or `make sync-dry-run` to only see the plan).

`make sync` compares files by name. Episodes already on the watch are left
alone, to keep their playback position. New ones are copied, and ones no longer
in rhythmbox are deleted from the watch, after a confirmation.
