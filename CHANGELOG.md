# 2.2.0 — 2026-12-24

- Retain views and rating percentages from video cards. Load the watch page separately from the HLS master playlist.
- Use `await client.get_video(url, load_playback=False)` to defer stream resolution. The default call still loads playback. If you load `"html"` directly, request `await video.load_sources("playback")` before reading stream fields, or let `video.download()` resolve them.
- Requires `eaf-base-api>=5.1.0`.

# 2.1.0 - 2026-12-11

- Add cookie-authenticated account access for watch history, likes, favorites, playlists, and subscribed creators.

# 2.0.1 - 2026-11-25

- Remove preset cookies that asserted age or access status on new sessions.

# 2.0.0

Release 2.0.0

Update pagination handling, validation, and documentation.

Changes since 1.4.4:

```text
README.md          |  14 +++++
 pyproject.toml     |   4 +-
 redtube_api/api.py | 157 ++++++++++++++++++++++++++++++++++++++++++++++-------
 3 files changed, 152 insertions(+), 23 deletions(-)
```

# Changelog

## 1.4.4 — 2026-10-27

- Accept bare video and playlist IDs and normalize profile routes to the paths the site supports.
- Return real thumbnail URLs instead of lazy-loading placeholders or raw srcset strings.
- Handle German, French, Spanish and Italian statistics and playlist counts more reliably.
- Load optional uploader and performer fields lazily and remove duplicate performer entries.
- Accept the supported user-playlist JSON shapes and resolve playlists without requiring a loaded display name.
- Export Amateur and User and support async client context management.
- Use the published `eaf-base-api>=4.2.5` dependency.

