# tagit

dependency: MP3-Tag-1.5, unzip it locally

## Usage

1. Refresh podcasts in rhythmbox, and delete the finished ones.
2. `./do.sh` copies and tags the episodes.
3. Plug in the watch, then `make sync` (or `make sync-dry-run` to only see the plan).

`make sync` compares files by name. Episodes already on the watch are left
alone, to keep their playback position. New ones are copied, and ones no longer
in rhythmbox are deleted from the watch, after a confirmation.
