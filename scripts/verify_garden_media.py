#!/usr/bin/env python3
"""Authoring checks using Pillow; CI and scene switching do not require this package."""

import json
from pathlib import Path

from PIL import Image, ImageChops, ImageStat

ROOT = Path(__file__).resolve().parents[1]


def main():
    manifest = json.loads((ROOT / "assets/garden/manifest.json").read_text())
    results = []
    for scene, assets in manifest["scenes"].items():
        path = ROOT / assets["animated"]["path"]
        with Image.open(path) as animation:
            assert animation.n_frames == 96, (scene, animation.n_frames)
            assert animation.info["loop"] == 0
            first = animation.convert("RGB")
            footer = first.crop((0, 448, 896, 560))
            seen = set()
            changed_regions = dict.fromkeys(("clouds", "petals", "water"), False)
            regions = {"clouds": (40, 40, 460, 155), "petals": (50, 155, 820, 335),
                       "water": (105, 337, 460, 409)}
            duration = 0
            edge_difference = None
            for i in range(animation.n_frames):
                animation.seek(i)
                rgba = animation.convert("RGBA")
                assert rgba.getextrema()[3] == (255, 255), (scene, i, "transparent holes")
                frame = rgba.convert("RGB")
                assert ImageChops.difference(footer, frame.crop((0, 448, 896, 560))).getbbox() is None, (scene, i, "moving text")
                seen.add(frame.tobytes())
                duration += animation.info["duration"]
                for name, box in regions.items():
                    if ImageChops.difference(first.crop(box), frame.crop(box)).getbbox():
                        changed_regions[name] = True
                if i == animation.n_frames-1:
                    diff = ImageChops.difference(first, frame)
                    edge_difference = sum(ImageStat.Stat(diff).mean)/3
            assert len(seen) > 80, (scene, "not enough distinct animation frames")
            assert all(changed_regions.values()), (scene, changed_regions)
            assert duration == 11520, (scene, duration)
            # A loop must return close to its starting composition, without a full-scene jump.
            assert edge_difference < 1.5, (scene, "loop seam", edge_difference)
            assert path.stat().st_size < 1_500_000, (scene, "over asset budget")
            results.append({"scene": scene, "frames": animation.n_frames, "loop_ms": duration,
                            "stationary_text": True, "opaque": True,
                            "changed_regions": changed_regions, "loop_seam_mean_rgb": round(edge_difference, 4),
                            "bytes": path.stat().st_size})
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
