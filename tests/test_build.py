import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from build import works

BASE = "https://id.linkcite.org/"


def vocabulary(path):
    return {"path": path, "title": path, "home": f"{BASE}{path}/scheme", "resources": 1}


class WorksTests(unittest.TestCase):
    def grouped(self, *paths):
        manifest = {"base": BASE, "vocabularies": [vocabulary(p) for p in paths], "texts": []}
        config = {"works": [{"path": "dehumanization"}, {"path": "iasp"}]}
        return {w["path"]: w for w in works(manifest, config)}

    def test_vocabularies_under_a_work(self):
        grouped = self.grouped("dehumanization/patterns", "dehumanization/frameworks")
        self.assertEqual([v["short"] for v in grouped["dehumanization"]["vocabularies"]], ["Patterns", "Frameworks"])
        self.assertNotIn("iasp", grouped)  # a work with no vocabulary gets no page

    def test_vocabulary_at_the_works_own_path(self):
        grouped = self.grouped("iasp")
        [v] = grouped["iasp"]["vocabularies"]
        self.assertEqual((v["href"], v["iri"], v["short"]), ("/iasp/scheme", BASE + "iasp", "Vocabulary"))

    def test_only_whole_segments(self):
        self.assertEqual(self.grouped("iasp-extra", "dehumanizationx/y"), {})


if __name__ == "__main__":
    unittest.main()
