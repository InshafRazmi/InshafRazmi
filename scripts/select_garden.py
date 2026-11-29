#!/usr/bin/env python3
"""Select the garden for the actual Asia/Colombo time using only Python's stdlib."""

import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
ZONE = ZoneInfo("Asia/Colombo")
START = "<!-- living-garden:start -->"
END = "<!-- living-garden:end -->"
SCENES = ("dawn", "day", "sunset", "night")


def scene_at(instant):
    if instant.tzinfo is None or instant.utcoffset() is None:
        raise ValueError("An aware datetime with an explicit timezone is required.")
    hour = instant.astimezone(ZONE).hour
    if 5 <= hour < 7:
        return "dawn"
    if 7 <= hour < 17:
        return "day"
    if 17 <= hour < 19:
        return "sunset"
    return "night"


def read_manifest(root):
    manifest = json.loads((root / "assets/garden/manifest.json").read_text())
    if set(manifest["scenes"]) != set(SCENES):
        raise ValueError("Manifest must contain exactly the four garden scenes.")
    for scene in SCENES:
        for kind, suffix in (("animated", ".gif"), ("static", ".png")):
            asset = manifest["scenes"][scene][kind]
            path = asset["path"]
            # Only immutable, content-addressed, repository-local files may be selected.
            if not re.fullmatch(rf"assets/garden/{scene}-[0-9a-f]{{12}}{re.escape(suffix)}", path):
                raise ValueError(f"Invalid asset path: {path}")
            data = (root / path).read_bytes()
            digest = hashlib.sha256(data).hexdigest()
            if digest != asset["sha256"] or f"-{digest[:12]}{suffix}" not in path:
                raise ValueError(f"Asset digest mismatch: {path}")
    return manifest


def block_for(scene, manifest):
    assets = manifest["scenes"][scene]
    gif, png = ("./" + assets[kind]["path"] for kind in ("animated", "static"))
    return f'''{START}
<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="{png}" />
  <img src="{gif}" alt="Inshaf Razmi — Full-Stack Developer. A {scene} garden with a pond, bridge, and flowering trees." width="100%" />
</picture>

<sub>{scene.title()} garden · Asia/Colombo · <a href="{png}">Static image</a> · <a href="./docs/GARDEN_PREVIEWS.md">All four scenes</a></sub>
{END}'''


def updated_readme(text, block):
    if text.count(START) != 1 or text.count(END) != 1:
        raise ValueError("README must have exactly one complete living-garden block.")
    before, rest = text.split(START)
    _, after = rest.split(END)
    if END in before:
        raise ValueError("Garden markers are out of order.")
    return before + block + after


def select(root, instant):
    manifest = read_manifest(root)
    scene = scene_at(instant)
    path = root / "README.md"
    old = path.read_text()
    new = updated_readme(old, block_for(scene, manifest))
    changed = old != new
    if changed:
        # Only this managed block is changed. No timestamp churn, state file, or asset copying.
        path.write_text(new)
    return scene, changed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--at", help="Testing only: aware ISO-8601 instant, e.g. 2026-11-29T05:00:00+05:30")
    args = parser.parse_args()
    instant = datetime.fromisoformat(args.at) if args.at else datetime.now(ZONE)
    scene, changed = select(args.root.resolve(), instant)
    print(f"scene={scene}")
    print(f"changed={str(changed).lower()}")


if __name__ == "__main__":
    main()
