"""Check the skill registry and scene graph against the tracked repository."""
import json
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key: {key}")
        result[key] = value
    return result


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique_keys)


class TestSkillRegistry(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.registry = read_json(ROOT / "skill-description.json")

    def test_registered_skill_paths(self):
        self.assertTrue(self.registry)
        for key, entry in self.registry.items():
            with self.subTest(skill=key):
                path = Path(entry["path"])
                self.assertFalse(path.is_absolute())
                self.assertNotIn("..", path.parts)
                if key != "_template":
                    self.assertEqual(len(path.parts), 3)
                    self.assertEqual(path.parts[:2], (entry["agent_type"], entry["sub_scene"]))
                skill = ROOT / "skills" / path / "SKILL.md"
                self.assertTrue(skill.is_file(), str(skill))

    def test_scene_references(self):
        scenes = sorted((ROOT / "scenes").glob("*/scene.json"))
        self.assertTrue(scenes)
        for scene in scenes:
            with self.subTest(scene=scene.parent.name):
                nodes = read_json(scene)["nodes"]
                self.assertTrue(nodes)
                ids = {node["id"] for node in nodes}
                self.assertEqual(len(ids), len(nodes), "Duplicate node ID")
                by_id = {node["id"]: node for node in nodes}
                for node in nodes:
                    with self.subTest(node=node["id"]):
                        self.assertIn(node["skill"], self.registry)
                        self.assertIn(node["handoff"], ("a2a", "complete"))
                        if node["handoff"] == "complete":
                            self.assertIn(node.get("next"), (None, "done"))
                            continue
                        self.assertIn(node["next"], ids)

                # Each declared route must eventually reach a terminal handoff.
                for start in ids:
                    current = start
                    seen = set()
                    while current in by_id and by_id[current]["handoff"] == "a2a":
                        self.assertNotIn(current, seen, f"Cycle from {start} at {current}")
                        seen.add(current)
                        current = by_id[current]["next"]
