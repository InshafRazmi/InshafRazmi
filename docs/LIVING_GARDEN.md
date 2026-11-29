# Living garden setup

This branch adds the supplied garden artwork to the profile README. The bio,
contact and project URLs, skills, authorship credit, and actual GitHub avatar are
preserved. The workflow changes only the marked garden block in `README.md`.

## Enable automatic switching

1. Review the branch and [all four animated previews](GARDEN_PREVIEWS.md).
2. Merge `profile/living-garden` into the repository's default branch, `main`.
   Merely pushing the feature branch does not activate scheduled runs or change
   the live profile. Its push-triggered workflow does validate and select a scene
   on the feature branch, so it can be checked before merging.
3. In **Settings → Actions → General**, allow GitHub Actions. The workflow requests
   `contents: write` only for the selection job. No PAT, secret, API key, paid
   service, or deployment is needed. Organization restrictions or branch rules
   can still prevent bot commits; allow the repository's `GITHUB_TOKEN` to write
   to `main` if those restrictions apply. This implementation never force-pushes.
4. Open **Actions → Living garden → Run workflow** and select `main` for an
   immediate refresh. The push caused by merging also runs the selector.

GitHub requires a `workflow_dispatch` workflow to exist on the default branch
before the manual-run button becomes available. After merging, that button can
also target a selected branch. Before merging, push-triggered feature-branch
runs provide the working end-to-end check.

## Scene clock

| Scene | Asia/Colombo | Boundary in UTC |
| --- | --- | --- |
| Dawn | 05:00–06:59:59 | 23:30 on the preceding UTC date |
| Day | 07:00–16:59:59 | 01:30 |
| Sunset | 17:00–18:59:59 | 11:30 |
| Night | 19:00–04:59:59 | 13:30 |

The selector uses Python's standard-library `zoneinfo.ZoneInfo("Asia/Colombo")`,
independent of the runner's timezone. Midnight remains night and produces no
change. It reads the actual clock when the selection job starts; it never infers
the scene from the cron expression that originally queued the job.

The UTC schedules run at each boundary and again 7 and 17 minutes later.
An additional check at minute 17 of every UTC hour recovers from missed jobs.
There are 36 scheduled checks daily, usually no-op checks, and normally only four
scene commits. Unchanged scenes do not write `README.md`, generate timestamps,
copy binary files, or create empty commits. A regenerated asset can also change
the managed block because its filename changes.

The scheduler serializes runs per branch. A non-fast-forward push caused by a
simultaneous human edit fails safely rather than overwriting it. A later retry
checks the latest branch and recomputes the current scene. Check the Actions log
if a run fails.

## Animation and fallback

- Each pre-rendered GIF contains 96 frames, loops indefinitely over 11.52 seconds,
  and uses a fixed palette plus transparent delta frames. All scenes have moving
  clouds, drifting petals, and pond ripples; daylight scenes have butterflies and
  night has softly moving fireflies instead.
  GIF's 256-color palette can introduce subtle gradient banding; the static PNG
  keeps full color, and the original supplied artwork remains in the repository.
- The illustration is taken directly from the four quadrants of the provided
  image. The original PNG is retained in `assets/garden/source/four-scenes.png`.
  No generated replacement artwork or external image service is used.
- The name and role occupy a separate stationary, high-contrast strip. Artwork
  motion never touches that strip. Even in a 256-pixel banner column inside a
  320-pixel phone viewport, the title is about 17.1 pixels and the role about 11.4 pixels; the bio and projects remain native
  readable README text below the artwork.
- The README uses `<picture>` to request the PNG for
  `prefers-reduced-motion: reduce` and the GIF otherwise. GitHub also offers its
  own animated-image playback preference. An always-visible **Static image** link
  provides an explicit fallback even in clients that ignore media queries or
  disable GIF autoplay. The first GIF frame is a complete, readable scene too.
- Each GIF and PNG has its own scene name and SHA-256 content prefix in its
  filename. Switching dawn/day/sunset/night changes the image URL instead of
  overwriting a shared `current.gif`. Regenerating changed artwork produces new
  URLs too. Reusing a cached copy of the same immutable scene is safe. No cache
  purge endpoint or cache-busting external service is needed.

## Honest GitHub limits

The profile README cannot execute JavaScript, read a viewer's clock, or change
an already-open page at a time boundary. Its scene is shared by everyone, based
on Colombo time at the last successful workflow run. The gentle animation is
inside the GIF; GitHub does not run application code from the README.

Scheduled Actions are best effort: GitHub can queue, delay, or drop runs, so an
exact-to-the-second visual change is impossible. Retries reduce the delay but
provide no uptime guarantee. A viewer may also need to reload the page after a
commit, and GitHub/CDN caching can briefly delay the updated README. Immutable
scene URLs avoid a stale image behind an unchanged URL; they cannot force a
viewer or GitHub to refresh an already loaded document.

In public repositories GitHub can disable scheduled workflows after 60 days
without activity. If that happens, re-enable the workflow in Actions and run it
manually. Bot-authored commits using `GITHUB_TOKEN` do not trigger another copy
of the push workflow. Fork PRs receive validation only, never write permissions.

Official references:
[schedule and manual-trigger behavior](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule),
[workflow delays](https://docs.github.com/en/actions/how-tos/troubleshoot-workflows),
[image caching](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/about-anonymized-urls),
[GitHub's animated-image preference](https://docs.github.com/en/enterprise-cloud@latest/account-and-profile/how-tos/account-settings/managing-accessibility-settings).

## Local checks and maintenance

Scene selection and the scheduled workflow require only Python 3.11+ with IANA
timezone data, already present on `ubuntu-latest`. No package install is needed:

```sh
python3 -m unittest discover -s tests -v
python3 scripts/select_garden.py
# Test an instant locally; this edits only the managed block.
python3 scripts/select_garden.py --at 2026-11-29T05:00:00+05:30
```

The tests cover all 1,440 minutes, all boundaries, UTC conversion across dates,
midnight, year/month/leap-day rollover, delayed jobs, idempotence, preservation
outside the managed block, immutable asset hashes, GIF frames/loop/duration,
PNG fallbacks, and existing profile links.

Only re-authoring media needs the optional Pillow dependency and DejaVu Sans fonts:

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements-artwork.txt
.venv/bin/python scripts/build_garden.py
.venv/bin/python scripts/verify_garden_media.py
python3 scripts/select_garden.py
```

Use `--font-dir /path/to/dejavu` if the fonts are not in the usual Linux locations.
The media verifier decodes every frame, checks stationary text, complete opaque
frames, visible movement, loop continuity, and the size budget. Review the new
manifest and media, then commit them together. Old content-addressed assets may
be retained for history/cache safety; they are never mutated in place.

The previous dark/light SVG banners remain available in `assets/` for easy
rollback, and the earlier README is preserved in Git history. To disable the
garden, disable its workflow in Actions before replacing the marked block.
