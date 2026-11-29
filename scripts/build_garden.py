#!/usr/bin/env python3
"""Build the committed garden media. Pillow is needed only for this authoring step."""

import argparse
import hashlib
import json
import math
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[1]
SCENES = ("dawn", "day", "sunset", "night")
WIDTH, ART_HEIGHT, HEIGHT = 896, 448, 560
FRAMES, FRAME_MS = 96, 120
TAU = 2 * math.pi


def font(size, bold=False, directory=None):
    name = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
    candidates = [Path(directory) / name] if directory else []
    candidates += [Path("/usr/share/fonts/TTF") / name,
                   Path("/usr/share/fonts/truetype/dejavu") / name]
    for candidate in candidates:
        if candidate.exists():
            return ImageFont.truetype(str(candidate), size)
    raise SystemExit("DejaVu Sans fonts required for asset authoring; use --font-dir.")


def garden_frame(art, scene, t, title_font, role_font):
    """All paths are periodic; the static text strip is composited after movement."""
    layer = Image.new("RGBA", art.size)
    pen = ImageDraw.Draw(layer)
    # A faint cloud bank moves over the existing painted sky.
    for index, (cx, cy, scale) in enumerate(((150, 114, 1), (390, 72, .65))):
        x = cx + 22 * math.sin(t + index)
        y = cy + 3 * math.cos(t + index)
        opacity = {"day": 31, "dawn": 23, "sunset": 22, "night": 14}[scene]
        for ox, oy, radius in ((-40, 5, 25), (-15, -4, 34), (20, 4, 29), (45, 9, 20)):
            r = radius * scale
            pen.ellipse((x+ox*scale-r, y+oy*scale-r*.45,
                         x+ox*scale+r, y+oy*scale+r*.45), fill=(229, 239, 250, opacity))
    layer = layer.filter(ImageFilter.GaussianBlur(2))
    pen = ImageDraw.Draw(layer)
    # Petals loop on small closed paths, so nothing snaps across the frame edge.
    for i in range(9):
        phase = t + i * TAU / 9
        x = 95 + i * 79 + 16 * math.sin(phase)
        y = 110 + (i * 53) % 260 + 18 * math.cos(phase)
        length = 3 + math.sin(phase * 2) ** 2
        angle = phase + i
        points = []
        for k in range(12):
            a = k * TAU / 12
            u, v = length * math.cos(a), 1.5 * math.sin(a)
            points.append((x+u*math.cos(angle)-v*math.sin(angle),
                           y+u*math.sin(angle)+v*math.cos(angle)))
        color = (255, 192, 219, 115 if scene == "night" else 185)
        pen.polygon(points, fill=color)
    # Water movement is restricted to the pond, below the bridge.
    for i, (x, y) in enumerate(((204, 346), (284, 384), (365, 358), (421, 395), (130, 375))):
        phase = t + i * 1.3
        radius = 16 + 4 * math.sin(phase)
        alpha = round(38 + 24 * (1 + math.cos(phase)) / 2)
        pen.arc((x-radius, y-2.5, x+radius, y+2.5), 12, 168,
                fill=(210, 234, 241, alpha), width=1)
        pen.arc((x-radius*.65, y+4, x+radius*.65, y+7), 190, 344,
                fill=(210, 234, 241, alpha//2), width=1)
    if scene != "night":
        # Butterflies follow closed paths; wing beats use an integer loop frequency.
        for i, (cx, cy) in enumerate(((245, 230), (485, 172))):
            phase = t + i * 2.6
            x, y = cx + 33 * math.sin(phase), cy + 13 * math.cos(phase * 2)
            wing = 2 + 5 * abs(math.sin(phase * 8))
            pen.ellipse((x-wing-1, y-6, x-1, y+2), fill=(255, 243, 200, 225))
            pen.ellipse((x+1, y-6, x+wing+1, y+2), fill=(255, 239, 193, 225))
            pen.ellipse((x-wing*.8-1, y, x-1, y+5), fill=(255, 211, 177, 215))
            pen.ellipse((x+1, y, x+wing*.8+1, y+5), fill=(255, 211, 177, 215))
            pen.line((x, y-5, x, y+5), fill=(78, 61, 48, 220), width=1)
    else:
        # Low-amplitude fireflies; no flashing and no full-frame brightness changes.
        for i in range(16):
            phase = t + i * 1.7
            x = 95 + (i * 101) % 690 + 7 * math.sin(phase)
            y = 210 + (i * 47) % 190 + 5 * math.cos(phase * 2)
            brightness = .4 + .6 * (1 + math.sin(phase)) / 2
            for radius, alpha in ((8, 9), (5, 22), (2, 105), (1, 230)):
                pen.ellipse((x-radius, y-radius, x+radius, y+radius),
                            fill=(255, 230, 139, round(alpha*brightness)))
    moving_art = Image.alpha_composite(art, layer).convert("RGB")
    output = Image.new("RGB", (WIDTH, HEIGHT), (13, 31, 35))
    output.paste(moving_art)
    text = ImageDraw.Draw(output)
    text.line((28, 448, 868, 448), fill=(133, 177, 160), width=1)
    text.text((28, 449), "Inshaf Razmi", font=title_font, fill=(247, 244, 231))
    text.text((31, 506), "Full-Stack Developer", font=role_font, fill=(208, 225, 215))
    return output


def named_asset(image, folder, scene, extension, **options):
    scratch = folder / f"{scene}.building.{extension}"
    image.save(scratch, **options)
    data = scratch.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    target = folder / f"{scene}-{digest[:12]}.{extension}"
    scratch.replace(target)
    return {"path": str(target.relative_to(ROOT)), "sha256": digest, "bytes": len(data)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=ROOT / "assets/garden/source/four-scenes.png")
    parser.add_argument("--font-dir", type=Path)
    args = parser.parse_args()
    source = Image.open(args.source).convert("RGB")
    w, h = source.size
    # Original sheet has an odd height: top 443 rows, bottom 444 rows. No seam is shared.
    boxes = ((0, 0, w//2, h//2), (w//2, 0, w, h//2),
             (0, h//2, w//2, h), (w//2, h//2, w, h))
    folder = ROOT / "assets/garden"
    folder.mkdir(parents=True, exist_ok=True)
    # These remain readable in a 256px README column on a 320px phone viewport.
    title_font, role_font = font(60, True, args.font_dir), font(40, False, args.font_dir)
    manifest = {"width": WIDTH, "height": HEIGHT, "frames": FRAMES,
                "duration_ms": FRAMES*FRAME_MS, "source_sha256": hashlib.sha256(args.source.read_bytes()).hexdigest(),
                "scenes": {}}
    posters = []
    for scene, box in zip(SCENES, boxes):
        art = source.crop(box).resize((WIDTH, ART_HEIGHT), Image.Resampling.LANCZOS).convert("RGBA")
        frames = [garden_frame(art, scene, TAU*i/FRAMES, title_font, role_font) for i in range(FRAMES)]
        poster = frames[0]
        # One palette for every frame prevents color flicker and improves delta compression.
        training = Image.new("RGB", (WIDTH, HEIGHT+16))
        training.paste(poster)
        swatches = [(255, 243, 200), (255, 192, 219), (255, 230, 139), (210, 234, 241)]
        train_pen = ImageDraw.Draw(training)
        for i, color in enumerate(swatches):
            train_pen.rectangle((i*224, HEIGHT, (i+1)*224-1, HEIGHT+15), fill=color)
        # Reserve palette slot 255 for unchanged transparent pixels in delta frames.
        palette = training.quantize(colors=255, method=Image.Quantize.MEDIANCUT)
        colors = palette.getpalette()
        colors[765:768] = colors[:3]
        palette.putpalette(colors)
        # A quantizer can select the duplicated last entry; map it to its opaque twin.
        indexed = [frame.quantize(palette=palette, dither=Image.Dither.NONE).point(list(range(255)) + [0]) for frame in frames]
        deltas = [indexed[0]]
        for previous, current in zip(indexed, indexed[1:]):
            delta = current.copy()
            unchanged = ImageChops.difference(previous, current).point([255] + [0]*255, mode="L")
            delta.paste(255, mask=unchanged)
            deltas.append(delta)
        gif = named_asset(deltas[0], folder, scene, "gif", save_all=True,
                          append_images=deltas[1:], loop=0, duration=FRAME_MS,
                          optimize=False, disposal=1, transparency=255)
        png = named_asset(poster, folder, scene, "png", optimize=True)
        manifest["scenes"][scene] = {"animated": gif, "static": png,
            "effects": ["clouds", "petals", "ripples", "fireflies" if scene == "night" else "butterflies"]}
        posters.append(poster)
        print(f"{scene}: {gif['bytes'] / 1024:.0f} KiB GIF, {png['bytes'] / 1024:.0f} KiB PNG")
        # Release the frame set before building the next scene.
        del frames, indexed, deltas
    (folder / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    previews = ROOT / "docs"
    previews.mkdir(exist_ok=True)
    sheet = Image.new("RGB", (1120, 752), (13, 31, 35))
    pen = ImageDraw.Draw(sheet)
    for i, (scene, poster) in enumerate(zip(SCENES, posters)):
        x, y = (i % 2)*560, (i // 2)*376
        pen.text((x+14, y+7), scene.upper(), font=font(16, True, args.font_dir), fill=(234, 236, 222))
        sheet.paste(poster.resize((560, 350), Image.Resampling.LANCZOS), (x, y+26))
    sheet.save(previews / "garden-four-states.jpg", quality=88, optimize=True)
    windows = {"dawn": "05:00–06:59", "day": "07:00–16:59", "sunset": "17:00–18:59", "night": "19:00–04:59"}
    preview_text = ["# Living garden — all four states", "", "Times use **Asia/Colombo**. These are the actual committed, looping GIFs, not mockups.",
                    "", "![All four garden scenes](garden-four-states.jpg)", "",
                    "[Setup and GitHub limitations](LIVING_GARDEN.md)", ""]
    local_cards = []
    for scene, assets in manifest["scenes"].items():
        gif, png = ("../" + assets[kind]["path"] for kind in ("animated", "static"))
        preview_text.extend([f"## {scene.title()} · {windows[scene]}", "",
            f'<picture><source media="(prefers-reduced-motion: reduce)" srcset="{png}" /><img src="{gif}" alt="{scene.title()} garden — Inshaf Razmi, Full-Stack Developer" width="100%" /></picture>',
            "", f"[Animated GIF]({gif}) · [Static PNG]({png}) · {assets['animated']['bytes'] // 1024} KiB · 11.52-second loop", ""])
        local_cards.append(f'<section><h2>{scene.title()} · {windows[scene]}</h2><picture><source media="(prefers-reduced-motion: reduce)" srcset="{png}" /><img src="{gif}" alt="{scene} garden" /></picture></section>')
    (previews / "GARDEN_PREVIEWS.md").write_text("\n".join(preview_text))
    qa = ROOT / ".garden-qa"
    qa.mkdir(exist_ok=True)
    (qa / "index.html").write_text('''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Garden media previews</title><style>body{margin:0;padding:16px;background:#0d1f23;color:#f7f4e7;font:16px/1.5 system-ui}main{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:20px}h2{font-size:16px;font-weight:500}img{display:block;width:100%;height:auto}section{min-width:0}@media(max-width:600px){main{grid-template-columns:1fr}}</style></head><body><main>''' + "".join(local_cards) + "</main></body></html>")
    print("Built all scenes. Run scripts/select_garden.py to update the README.")


if __name__ == "__main__":
    main()
