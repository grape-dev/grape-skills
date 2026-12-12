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
                for field in ("name", "description"):
                    self.assertTrue(entry[field].strip(), f"Blank {field}")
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
                config = read_json(scene)
                self.assertIn(config.get("onboarding", "repo-onboarding"), self.registry)
                nodes = config["nodes"]
                self.assertGreaterEqual(len(nodes), 2)
                ids = {node["id"] for node in nodes}
                self.assertEqual(len(ids), len(nodes), "Duplicate node ID")
                self.assertNotIn("done", ids, "Reserved terminal ID")
                by_id = {node["id"]: node for node in nodes}
                for node in nodes:
                    with self.subTest(node=node["id"]):
                        self.assertTrue(node["id"].strip())
                        self.assertIn(node["skill"], self.registry)
                        self.assertEqual(node["tag"], self.registry[node["skill"]]["agent_type"])
                        self.assertEqual(node["mode"], "emit")
                        self.assertIn(node["handoff"], ("a2a", "complete"))
                        if node["handoff"] == "complete":
                            self.assertEqual(node.get("next"), "done")
                            continue
                        self.assertIn(node["next"], ids)

                # The runtime enters at nodes[0] and follows a single next edge.
                current = nodes[0]["id"]
                seen = set()
                while current != "done":
                    self.assertNotIn(current, seen, f"Cycle at {current}")
                    seen.add(current)
                    current = by_id[current]["next"]
                self.assertEqual(ids, seen, "Unreachable scene nodes")
