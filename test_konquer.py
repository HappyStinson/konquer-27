import json
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

from konquer import ROOT, assign_ids, contrast, find_note, ink, load, page, parse_goals


def shape(value):
    """The keys and placeholders of a locale, without its words."""
    if isinstance(value, dict):
        return {k: shape(v) for k, v in value.items()}
    if isinstance(value, list):
        return [shape(v) for v in value]
    return sorted(re.findall(r"\{\w+\}", value))


class Goals(unittest.TestCase):
    def test_example(self):
        rows = parse_goals((ROOT / "example/goals.md").read_text(encoding="utf-8"), "27 for 2027", ["Free space"])
        self.assertEqual([(r["title"], r["note"]) for r in rows],
                         [("Read twelve books", "One a month is enough."), ("Run a race", "5 km · 10 km")])

    def test_ids_survive_rewording_and_reordering(self):
        known, _ = assign_ids([{"number": 1, "title": "Buy a bicycle"}, {"number": 2, "title": "Bake sourdough"}], {})
        rows = [{"number": 1, "title": "Bake sourdough"}, {"number": 2, "title": "Learn to juggle"}, {"number": 3, "title": "Buy a red bicycle"}]
        after, changes = assign_ids(rows, known)
        self.assertEqual([r["id"] for r in rows], ["bake-sourdough", "learn-to-juggle", "buy-a-bicycle"])
        self.assertEqual(len(changes), 2)
        self.assertIn("learn-to-juggle", assign_ids([{"number": 1, "title": "Bake sourdough"}], after)[0])

    def test_renamed_note_is_found(self):
        with tempfile.TemporaryDirectory() as d:
            new = Path(d) / "New name.md"
            new.write_text("## 27 for 2027\n\n1. Goal\n", encoding="utf-8")
            self.assertEqual(find_note(Path(d) / "Old name.md", "27 for 2027"), new)


class Pages(unittest.TestCase):
    def test_every_theme_and_language_builds(self):
        cfg = load(ROOT / "config.example.json")
        for theme in (ROOT / "themes").glob("*/theme.json"):
            for lang in (ROOT / "locales").glob("*.json"):
                self.assertNotIn("@@", page({**cfg, "theme": theme.parent.name, "language": lang.stem}))

    def test_colours_are_readable(self):
        for q in load(ROOT / "config.example.json")["quarters"]:
            self.assertGreaterEqual(contrast(q["color"], ink(q["color"])), 4.5)
        for f in (ROOT / "themes").glob("*/theme.json"):
            hero = load(f)["hero"]
            for key in ("text", "muted"):
                for ground in ("background", "glow"):
                    self.assertGreaterEqual(contrast(hero[key], hero[ground]), 4.5, f"{f.parent.name}: {key} on {ground}")


class Language(unittest.TestCase):
    def test_locales_have_the_same_texts(self):
        en = shape(load(ROOT / "locales/en.json"))
        for f in (ROOT / "locales").glob("*.json"):
            self.assertEqual(shape(load(f)), en, f.name)

    def test_swedish_only_in_translations(self):
        letters = re.compile("[\u00e5\u00e4\u00f6\u00c5\u00c4\u00d6]")
        files = subprocess.run(["git", "ls-files", "-co", "--exclude-standard"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split("\n")
        for name in filter(None, files):
            path = ROOT / name
            if name == "locales/sv.json" or not path.exists():
                continue
            text = path.read_text(encoding="utf-8")
            if path.name == "theme.json":
                theme = json.loads(text)
                theme["tagline"].pop("sv", None)
                text = json.dumps(theme, ensure_ascii=False)
            self.assertIsNone(letters.search(text), name)


if __name__ == "__main__":
    unittest.main()
