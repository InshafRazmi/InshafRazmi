# Living garden verification

Verified on 2026-11-29 on `profile/living-garden`. The live profile's default
branch remains unchanged. Its base is `5d4e50e7d66348241c2473b41588ea793aa913b7`.

## Automated checks

`python3 -S -m unittest discover -s tests -v` passes **22 tests** with site packages
disabled. This confirms that neither scene switching nor CI needs Pillow or any
other Python package installation.

- All 1,440 minutes and each boundary's adjacent seconds, including midnight.
- UTC conversion over the previous date, host timezone independence, and
  month/year/leap-day rollover.
- A delayed job selects the actual current scene. Repeated checks and crossing
  midnight within the night scene leave the README unchanged.
- Exactly 36 off-hour cron checks daily, including the four boundaries and their
  recovery checks.
- GIF headers, frame counts, durations, infinite looping, PNG dimensions, complete
  SHA-256 hashes, safe paths, and the four distinct scene URLs.
- Updating the managed block preserves all text outside it; malformed markers or
  corrupt assets fail before writing the README.

The actual README body after the former banner was also compared byte-for-byte
with the base README. The bio, all three project URLs, contact URL, skills, and
authorship credit match exactly. No GitHub account/profile-photo settings were
modified.

## Media decoding

`python3 scripts/verify_garden_media.py` decodes all **384 frames** across four
GIFs. Every GIF has 96 frames, an 11.52-second infinite loop, and complete opaque
frames. Pixel comparisons confirm that the entire text strip is stationary and
the garden regions move. The last-to-first transition's mean RGB difference is
below 0.07/255 for every scene, without a full-scene jump.

| Scene | GIF size | Frames | Loop |
| --- | ---: | ---: | ---: |
| Dawn | 547,753 bytes | 96 | 11.52 s |
| Day | 558,434 bytes | 96 | 11.52 s |
| Sunset | 537,191 bytes | 96 | 11.52 s |
| Night | 620,911 bytes | 96 | 11.52 s |

The optional media-authoring script uses the included source artwork and Pillow
12.3.0. The scheduled workflow only selects already-committed media.

## Actual GitHub browser rendering

Chrome 147 was used against the [rendered feature-branch README](https://github.com/InshafRazmi/InshafRazmi/tree/profile/living-garden),
not just a local mockup. GitHub's lazy image loading was handled by scrolling the
README into view.

| View | Result |
| --- | --- |
| Desktop, 1280 px | GIF loads; two screenshot frames show actual movement; no horizontal overflow |
| Desktop, reduced motion | `<picture>` selects the PNG; GitHub preserves the reduced-motion source |
| Phone, 390 px | GIF loads and moves; document width remains 390 px; project links and bio remain present |
| Compact phone, 320 px | GIF loads and moves; document width remains 320 px; enlarged stationary labels remain readable |

All four scene files were also loaded and animated together in the local media
preview, including the reduced-motion PNG selection. The four-state gallery
uses these same committed assets.

See the [browser report](verification/browser-report.json),
[desktop screenshot](verification/desktop.png), and
[320 px phone screenshot](verification/mobile-320.png).

To repeat browser verification, install no npm packages; use Node 22+ and Chrome:

```sh
node scripts/verify_garden_browser.mjs https://github.com/InshafRazmi/InshafRazmi/tree/profile/living-garden
```

Set `CHROME_BIN` if Chrome is not named `google-chrome-stable`. Screenshots and
the report are written to the ignored `.garden-qa/` directory.

## GitHub Actions end to end

- [First run, attempt 1](https://github.com/InshafRazmi/InshafRazmi/actions/runs/46262275727/attempts/1):
  both jobs passed. The intentionally initialized dawn preview was selected as
  sunset from the actual Colombo clock. `github-actions[bot]` pushed commit
  `029ba8d6cb0ffaeb447574a8bc6cbcfeac40d808`, changing only the README scene block.
- [Repeat run, attempt 2](https://github.com/InshafRazmi/InshafRazmi/actions/runs/46262275727/attempts/2):
  both jobs passed with `SCENE=sunset`, `CHANGED=false`, and the commit step
  **skipped**. No additional scene commit was created.
- [Final-media run](https://github.com/InshafRazmi/InshafRazmi/actions/runs/46262743535):
  both jobs passed after the compact-phone lettering was enlarged.

The scheduled timer and default-branch manual button are intentionally not live
yet: this delivery is on a separate branch. Merge into `main` to activate them.
Push-triggered executions already verify the same time selector, permissions,
checks, and commit behavior without changing the current public profile.

GitHub can delay or drop scheduled events, an already-open page will not switch
itself, and GIF playback respects viewer settings. See
[setup and platform limitations](LIVING_GARDEN.md) and
[all four actual animated previews](GARDEN_PREVIEWS.md).
