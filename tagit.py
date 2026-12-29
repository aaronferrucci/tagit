#! /usr/bin/env python3
"""Copy podcast episodes from rhythmbox's storage to this directory, and tag them.

Each episode gets the three tags the garmin watch needs:
  TALB: podcast name, from the episode's directory name
  TCON: "Podcast"
  TIT2: episode title, from rhythmbox's db

Episodes from the previous run that are no longer in rhythmbox are removed from
this directory. The current episodes are listed in sync.list, for sync.py.
"""
import argparse
import os
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from urllib.parse import unquote

HOME = os.path.expanduser('~')
LIST = 'sync.list'
RHYTHMBOX_DB = os.path.join(HOME, '.local/share/rhythmbox/rhythmdb.xml')


def find_episodes(music_dir):
  """Map file name to path, for the mp3 files in each podcast's directory."""
  episodes = {}
  for podcast in sorted(os.listdir(music_dir)):
    podcast_dir = os.path.join(music_dir, podcast)
    if not os.path.isdir(podcast_dir):
      continue
    for name in sorted(os.listdir(podcast_dir)):
      path = os.path.join(podcast_dir, name)
      if not name.lower().endswith('.mp3'):
        print("warning: ignoring '%s', not an mp3" % path)
      elif name in episodes:
        sys.exit("Two episodes have the same file name, nothing changed:\n  %s\n  %s" % (episodes[name], path))
      else:
        episodes[name] = path
  return episodes


def read_db(db):
  """Yield (path, title, hidden) for the local files in rhythmbox's db.

  Hidden entries are deleted episodes.
  """
  for entry in ET.parse(db).getroot().findall('entry'):
    location = entry.findtext('location') or ''
    if location.startswith('file://'):
      path = unquote(location[len('file://'):])
      yield path, entry.findtext('title') or '', entry.findtext('hidden') == '1'


def copy_and_tag(source, target, tags):
  # Work on a temporary copy, so that the target is never left untagged.
  temp = target + '.tmp'
  try:
    shutil.copyfile(source, temp)
    for tag, value in tags:
      subprocess.run(['id3v2', '--' + tag, value, temp], check=True)
    os.replace(temp, target)
  finally:
    if os.path.exists(temp):
      os.remove(temp)


def main():
  parser = argparse.ArgumentParser(description='copy and tag podcast episodes from rhythmbox.')
  parser.add_argument('--music', default=os.path.join(HOME, 'Music'), help='podcast storage (default: %(default)s)')
  parser.add_argument('--db', default=RHYTHMBOX_DB,
                      help="rhythmbox's db (default: %(default)s)")
  parser.add_argument('--out', default=os.path.dirname(os.path.abspath(__file__)),
                      help='output directory (default: %(default)s)')
  args = parser.parse_args()

  if not shutil.which('id3v2'):
    sys.exit("id3v2 isn't installed.")
  episodes = find_episodes(args.music)
  if not episodes:
    sys.exit("No episodes in %s, nothing changed." % args.music)
  titles = {path: title for path, title, hidden in read_db(args.db) if not hidden}

  # remove last run's episodes that are gone from rhythmbox
  listfile = os.path.join(args.out, LIST)
  if os.path.exists(listfile):
    with open(listfile) as fd:
      previous = fd.read().splitlines()
    for name in previous:
      old = os.path.join(args.out, name)
      if name and name not in episodes and os.path.isfile(old):
        print("removing %s" % name)
        os.remove(old)

  for name, path in episodes.items():
    podcast = os.path.basename(os.path.dirname(path))
    title = titles.get(path)
    print("%s: %s" % (podcast, title or name))
    tags = [('TALB', podcast), ('TCON', 'Podcast')]
    if title:
      tags.append(('TIT2', title))
    if not title:
      print("  warning: no title in rhythmbox, keeping the file's own title, if any")
    elif title == name:
      print("  warning: rhythmbox only has the file name as a title")
    copy_and_tag(path, os.path.join(args.out, name), tags)

  with open(listfile, 'w') as fd:
    fd.writelines(name + '\n' for name in episodes)
  print("%d episodes ready." % len(episodes))


if __name__ == '__main__':
  try:
    main()
  except (OSError, ET.ParseError, subprocess.CalledProcessError) as e:
    sys.exit("Failed: %s" % e)
