"""Runtime checks: Python standard library only, including GIF block inspection."""

from datetime import datetime, timedelta, timezone
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import shutil
import struct
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("select_garden", ROOT / "scripts/select_garden.py")
garden = importlib.util.module_from_spec(spec)
spec.loader.exec_module(garden)


def gif_info(data):
    if data[:6] not in (b"GIF89a", b"GIF87a"):
        raise ValueError("Not a GIF")
    width, height, packed = struct.unpack_from("<HHB", data, 6)
    position = 13 + (3*(2**((packed & 7)+1)) if packed & 128 else 0)
    durations, loop, delay = [], None, 0

    def blocks():
        nonlocal position
        output = b""
        while True:
            size = data[position]
            position += 1
            if size == 0:
                return output
            output += data[position:position+size]
            position += size

    while position < len(data):
        marker = data[position]
        position += 1
        if marker == 0x3B:
            return width, height, durations, loop
        if marker == 0x21:
            kind = data[position]
            position += 1
            payload = blocks()
            if kind == 0xF9:
                delay = struct.unpack_from("<H", payload, 1)[0]*10
            elif kind == 0xFF and payload.startswith(b"NETSCAPE2.0\x01"):
                loop = struct.unpack_from("<H", payload, 12)[0]
        elif marker == 0x2C:
            flags = data[position+8]
            position += 9
            if flags & 128:
                position += 3*(2**((flags & 7)+1))
            position += 1  # LZW minimum code size
            blocks()
            durations.append(delay)
        else:
            raise ValueError(f"Unexpected GIF block {marker:#x}")
    raise ValueError("GIF trailer missing")


class TimeSelectionTests(unittest.TestCase):
    def at(self, clock, date="2026-11-29"):
        return datetime.fromisoformat(f"{date}T{clock}+05:30")

    def test_every_time_boundary_including_midnight(self):
        cases = {"00:00:00": "night", "04:59:59": "night", "05:00:00": "dawn",
                 "06:59:59": "dawn", "07:00:00": "day", "16:59:59": "day",
                 "17:00:00": "sunset", "18:59:59": "sunset", "19:00:00": "night",
                 "23:59:59": "night"}
        for clock, expected in cases.items():
            with self.subTest(clock=clock):
                self.assertEqual(garden.scene_at(self.at(clock)), expected)

    def test_all_1440_minutes(self):
        start = self.at("00:00:00")
        counts = dict.fromkeys(garden.SCENES, 0)
        for minute in range(1440):
            expected = ("dawn" if 300 <= minute < 420 else "day" if 420 <= minute < 1020
                        else "sunset" if 1020 <= minute < 1140 else "night")
            actual = garden.scene_at(start + timedelta(minutes=minute))
            self.assertEqual(actual, expected, minute)
            counts[actual] += 1
        self.assertEqual(counts, {"dawn": 120, "day": 600, "sunset": 120, "night": 600})

    def test_utc_conversions_and_previous_date(self):
        for instant, expected in [("2026-11-28T23:29:59+00:00", "night"),
                                  ("2026-11-28T23:30:00+00:00", "dawn"),
                                  ("2026-11-29T01:30:00+00:00", "day"),
                                  ("2026-11-29T11:30:00+00:00", "sunset"),
                                  ("2026-11-29T13:30:00+00:00", "night"),
                                  ("2026-11-29T18:30:00+00:00", "night")]:
            self.assertEqual(garden.scene_at(datetime.fromisoformat(instant)), expected)

    def test_non_colombo_host_timezone(self):
        instant = datetime.fromisoformat("2026-11-29T16:59:59+05:30")
        for offset in (-12, -5, 0, 9, 14):
            self.assertEqual(garden.scene_at(instant.astimezone(timezone(timedelta(hours=offset)))), "day")

    def test_month_year_and_leap_day_rollover(self):
        for date in ("2026-12-31", "2028-02-28", "2028-02-29"):
            last = self.at("23:59:59", date)
            self.assertEqual(garden.scene_at(last), "night")
            self.assertEqual(garden.scene_at(last+timedelta(seconds=1)), "night")
            self.assertEqual(garden.scene_at(last+timedelta(hours=5, seconds=1)), "dawn")

    def test_late_run_uses_actual_time(self):
        # A sunset job delayed beyond 19:00 must choose night, not its cron's intended scene.
        self.assertEqual(garden.scene_at(self.at("19:12:00")), "night")

    def test_naive_datetime_is_rejected(self):
        with self.assertRaises(ValueError):
            garden.scene_at(datetime(2026, 11, 29, 5))


class AssetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manifest = garden.read_manifest(ROOT)

    def test_all_four_animated_gifs_decode_structurally(self):
        for scene, assets in self.manifest["scenes"].items():
            with self.subTest(scene=scene):
                data = (ROOT / assets["animated"]["path"]).read_bytes()
                width, height, durations, loop = gif_info(data)
                self.assertEqual((width, height), (896, 560))
                self.assertEqual(len(durations), 96)
                self.assertEqual(set(durations), {120})
                self.assertEqual(sum(durations), self.manifest["duration_ms"])
                self.assertEqual(loop, 0)
                self.assertLess(len(data), 1_500_000, "Keep each animated banner under 1.5 MB")

    def test_static_png_fallbacks_and_content_hashes(self):
        for assets in self.manifest["scenes"].values():
            data = (ROOT / assets["static"]["path"]).read_bytes()
            self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")
            self.assertEqual(struct.unpack_from(">II", data, 16), (896, 560))
            self.assertEqual(len(data), assets["static"]["bytes"])
        # read_manifest validates every file's complete SHA-256 and hash-bearing filename.

    def test_original_artwork_is_preserved(self):
        data = (ROOT / "assets/garden/source/four-scenes.png").read_bytes()
        self.assertEqual(hashlib.sha256(data).hexdigest(), self.manifest["source_sha256"])

    def test_day_and_night_have_appropriate_effects(self):
        for scene in garden.SCENES:
            effects = self.manifest["scenes"][scene]["effects"]
            self.assertTrue({"clouds", "petals", "ripples"}.issubset(effects))
            self.assertIn("fireflies" if scene == "night" else "butterflies", effects)

    def test_every_readme_scene_has_distinct_cache_safe_urls(self):
        blocks = [garden.block_for(scene, self.manifest) for scene in garden.SCENES]
        self.assertEqual(len(set(blocks)), 4)
        for scene, block in zip(garden.SCENES, blocks):
            self.assertIn("prefers-reduced-motion: reduce", block)
            self.assertIn(self.manifest["scenes"][scene]["animated"]["path"], block)
            self.assertIn(self.manifest["scenes"][scene]["static"]["path"], block)
            self.assertIn("Static image", block)


class ReadmeUpdateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        shutil.copytree(ROOT / "assets/garden", self.root / "assets/garden")
        self.path = self.root / "README.md"
        self.prefix = "<!-- Keep my profile photo untouched -->\n"
        self.suffix = "\n\nMy existing bio.\n[Project](https://github.com/InshafRazmi/EduVora)\n"
        self.path.write_text(self.prefix + garden.START + "\nold\n" + garden.END + self.suffix)

    def test_only_managed_block_changes(self):
        scene, changed = garden.select(self.root, datetime.fromisoformat("2026-11-29T05:00:00+05:30"))
        self.assertEqual((scene, changed), ("dawn", True))
        text = self.path.read_text()
        self.assertTrue(text.startswith(self.prefix))
        self.assertTrue(text.endswith(self.suffix))

    def test_repeated_checks_and_next_date_same_scene_are_noops(self):
        for instant, changed in [("2026-11-29T07:00:00+05:30", True),
                                 ("2026-11-29T12:37:00+05:30", False),
                                 ("2026-11-30T07:00:00+05:30", False)]:
            self.assertEqual(garden.select(self.root, datetime.fromisoformat(instant)), ("day", changed))

    def test_midnight_does_not_create_a_commit(self):
        garden.select(self.root, datetime.fromisoformat("2026-11-29T23:59:59+05:30"))
        self.assertEqual(garden.select(self.root, datetime.fromisoformat("2026-11-30T00:00:00+05:30")), ("night", False))

    def test_transition_changes_once(self):
        garden.select(self.root, datetime.fromisoformat("2026-11-29T16:59:59+05:30"))
        self.assertEqual(garden.select(self.root, datetime.fromisoformat("2026-11-29T17:00:00+05:30")), ("sunset", True))
        self.assertEqual(garden.select(self.root, datetime.fromisoformat("2026-11-29T17:47:00+05:30")), ("sunset", False))

    def test_missing_duplicate_and_reversed_markers_fail_safely(self):
        for text in ("No markers", garden.START*2+garden.END, garden.END+garden.START):
            self.path.write_text(text)
            with self.assertRaises(ValueError):
                garden.select(self.root, datetime.now(timezone.utc))
            self.assertEqual(self.path.read_text(), text)

    def test_invalid_asset_path_is_rejected(self):
        path = self.root / "assets/garden/manifest.json"
        manifest = json.loads(path.read_text())
        manifest["scenes"]["dawn"]["animated"]["path"] = "../../README.md"
        path.write_text(json.dumps(manifest))
        with self.assertRaises(ValueError):
            garden.read_manifest(self.root)

    def test_modified_asset_is_rejected_before_readme_write(self):
        manifest = garden.read_manifest(self.root)
        asset = self.root / manifest["scenes"]["night"]["animated"]["path"]
        asset.write_bytes(b"not an image")
        old = self.path.read_text()
        with self.assertRaises(ValueError):
            garden.select(self.root, datetime.now(timezone.utc))
        self.assertEqual(self.path.read_text(), old)


class ProfileTests(unittest.TestCase):
    def test_existing_project_and_contact_links_are_preserved(self):
        text = (ROOT / "README.md").read_text()
        for url in ("https://github.com/InshafRazmi/ArmStrong-Fitness",
                    "https://github.com/InshafRazmi/Eco-Share",
                    "https://github.com/InshafRazmi/EduVora", "mailto:razmiinshaf@gmail.com"):
            self.assertIn(url, text)
        self.assertIn("I'm **Inshaf**, a full-stack developer", text)
        self.assertIn("Designed &amp; built by me", text)

    def test_readme_has_one_managed_block(self):
        text = (ROOT / "README.md").read_text()
        self.assertEqual(text.count(garden.START), 1)
        self.assertEqual(text.count(garden.END), 1)

    def test_cron_contains_all_boundaries_and_off_hour_recovery(self):
        workflow = (ROOT / ".github/workflows/living-garden.yml").read_text()
        expressions = re.findall(r"- cron: '([^']+)'", workflow)
        checks = set()
        for expression in expressions:
            minute, hour, *daily = expression.split()
            self.assertEqual(daily, ["*", "*", "*"])
            minutes = [int(item) for item in minute.split(",")]
            hours = range(24) if hour == "*" else [int(item) for item in hour.split(",")]
            checks.update((h, m) for h in hours for m in minutes)
        self.assertEqual(len(checks), 36)
        for hour in (1, 11, 13, 23):
            for minute in (30, 37, 47):
                self.assertIn((hour, minute), checks)
        for hour in range(24):
            self.assertIn((hour, 17), checks)
        self.assertTrue(all(minute != 0 for _, minute in checks))


if __name__ == "__main__":
    unittest.main()
