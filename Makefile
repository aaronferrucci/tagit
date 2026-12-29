.PHONY: all sync sync-dry-run
# copy and tag the current podcast episodes
all:
	@./tagit.py

# update the podcast folder on the watch
sync:
	@./sync.py
sync-dry-run:
	@./sync.py --dry-run
