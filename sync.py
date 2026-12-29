#! /usr/bin/env python3
"""Sync podcast episodes to a garmin watch mounted over MTP.

Files are compared by name:
  on both sides:   left alone, so the watch keeps its playback position
  on laptop only:  copied to the watch
  on watch only:   deleted from the watch (after confirmation)

"On the laptop" means listed in sync.list, which tagit.py generates from
rhythmbox's podcast directories.
"""
import argparse
import glob
import os
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from urllib.parse import quote

from tagit import RHYTHMBOX_DB, read_db

GARMIN_USB_VENDOR = '091e'
# leave some room on the watch for filesystem overhead
SPARE_BYTES = 5 * 1000 * 1000


def find_podcast_dir():
  gvfs = '/run/user/%d/gvfs' % os.getuid()
  found = glob.glob('%s/mtp:host=%s_*/*/Podcasts' % (gvfs, GARMIN_USB_VENDOR))
  if not found:
    sys.exit("No garmin watch with a Podcasts folder found. Is it plugged in and mounted?")
  if len(found) > 1:
    sys.exit("Found more than one Podcasts folder, not sure which to use:\n  " + "\n  ".join(found))
  return found[0]


def gio_location(path):
  """Convert a gvfs path to its mtp:// uri. Other paths are unchanged."""
  if '/gvfs/mtp:host=' not in path:
    return path
  host, rest = path.split('/gvfs/mtp:host=', 1)[1].split('/', 1)
  return 'mtp://%s/%s' % (host, quote(rest))


def gio(*args):
  # plain cp isn't supported on the MTP mount, but gio is
  return subprocess.run(['gio', *args]).returncode == 0


def is_mp3(name):
  return name.lower().endswith('.mp3')


def read_list(filename):
  try:
    with open(filename) as fd:
      names = [line.rstrip('\n') for line in fd]
  except FileNotFoundError:
    sys.exit("No %s. Run do.sh first." % filename)
  for name in names:
    if name and not is_mp3(name):
      print("warning: ignoring '%s', not an mp3" % name)
  names = sorted({name for name in names if is_mp3(name)})
  if not names:
    sys.exit("%s has no episodes, refusing to sync." % filename)
  return names


def read_labels(db):
  """Map file name to "podcast: title", including rhythmbox's deleted episodes."""
  current, deleted = {}, {}
  try:
    for path, title, hidden in read_db(db):
      if title:
        podcast = os.path.basename(os.path.dirname(path))
        labels = deleted if hidden else current
        labels.setdefault(os.path.basename(path), set()).add("%s: %s" % (podcast, title))
  except (OSError, ET.ParseError) as e:
    print("warning: can't read titles from rhythmbox (%s), showing file names" % e)
  # A name shared by several episodes is ambiguous, so it gets no label.
  return {name: next(iter(labels)) for name, labels in {**deleted, **current}.items() if len(labels) == 1}


def watch_files(podcast_dir):
  """Map name to size, for mp3 files directly inside podcast_dir."""
  with os.scandir(podcast_dir) as entries:
    return {e.name: e.stat().st_size for e in entries if e.is_file() and is_mp3(e.name)}


def mb(size):
  return '%.1f MB' % (size / 1e6)


def copy(source, podcast_dir):
  """Copy a file to the watch and check its size there."""
  name = os.path.basename(source)
  target = gio_location(os.path.join(podcast_dir, name))
  ok = False
  try:
    ok = (gio('copy', os.path.abspath(source), target)
          and watch_files(podcast_dir).get(name) == os.path.getsize(source))
  finally:
    # Don't leave a partial copy: the next sync would see it as already there.
    if not ok and name in watch_files(podcast_dir):
      gio('remove', target)
  return ok


def main():
  parser = argparse.ArgumentParser(description='sync podcast episodes to a garmin watch.')
  parser.add_argument('--dry-run', '-n', action='store_true', help='show the plan, change nothing')
  parser.add_argument('--list', default='sync.list', help='file listing the wanted episodes (default: %(default)s)')
  parser.add_argument('--podcast-dir', help='sync to this directory instead of looking for a watch (for testing)')
  parser.add_argument('--db', default=RHYTHMBOX_DB, help="rhythmbox's db, for titles (default: %(default)s)")
  args = parser.parse_args()

  wanted = read_list(args.list)
  podcast_dir = args.podcast_dir or find_podcast_dir()
  on_watch = watch_files(podcast_dir)

  local = {name: name if os.path.isfile(name) else None for name in wanted}
  to_copy = [name for name in wanted if name not in on_watch]
  to_delete = sorted(name for name in on_watch if name not in local)
  keep = [name for name in wanted if name in on_watch]

  missing = [name for name in to_copy if not local[name]]
  if missing:
    sys.exit("These episodes need copying but aren't here. Run do.sh first.\n  " + "\n  ".join(missing))

  labels = read_labels(args.db)
  def label(name):
    return labels.get(name, name)

  print("watch: %s" % podcast_dir)
  print("\nkeep (%d):" % len(keep))
  for name in keep:
    print("  %s" % name)
    if local[name] and os.path.getsize(local[name]) != on_watch[name]:
      print("    warning: size differs (laptop %d, watch %d bytes), leaving it alone. If it won't"
            " play, delete it from the watch and sync again."
            % (os.path.getsize(local[name]), on_watch[name]))
  print("\ndelete from watch (%d):" % len(to_delete))
  for name in to_delete:
    print("  %s (%s)" % (label(name), mb(on_watch[name])))
  print("\ncopy to watch (%d):" % len(to_copy))
  for name in to_copy:
    print("  %s (%s)" % (label(name), mb(os.path.getsize(local[name]))))
  print()

  if not to_copy and not to_delete:
    print("Nothing to do.")
    return

  needed = sum(os.path.getsize(local[name]) for name in to_copy)
  available = shutil.disk_usage(podcast_dir).free + sum(on_watch[name] for name in to_delete)
  if to_copy and needed + SPARE_BYTES > available:
    sys.exit("Not enough room: need %s, will have %s. Nothing changed." % (mb(needed), mb(available)))

  if args.dry_run:
    print("Dry run, nothing changed.")
    return

  try:
    answer = input("Delete %d and copy %d? [y/N] " % (len(to_delete), len(to_copy)))
  except EOFError:
    answer = ''
  if answer.strip().lower() not in ('y', 'yes'):
    print("Nothing changed.")
    return

  for name in to_delete:
    print("deleting %s" % label(name))
    if not gio('remove', gio_location(os.path.join(podcast_dir, name))):
      sys.exit("Could not delete %s, stopping." % label(name))
  for name in to_copy:
    print("copying %s" % label(name))
    if not copy(local[name], podcast_dir):
      sys.exit("Could not copy %s, stopping. Run sync again to continue." % label(name))
  print("Done: deleted %d, copied %d, kept %d." % (len(to_delete), len(to_copy), len(keep)))


if __name__ == '__main__':
  try:
    main()
  except KeyboardInterrupt:
    sys.exit("\nInterrupted. Run sync again to continue.")
