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



class MemberListTests(unittest.TestCase):
    """An ordered collection keeps its order: the blank list cells become <collection>#1 … #n."""

    def graph(self, items, collection=BASE + "iasp/collections/order"):
        from rdflib import BNode, Graph, Literal, URIRef
        from rdflib.collection import Collection
        from rdflib.namespace import SKOS
        g, head = Graph(), BNode()
        Collection(g, head, [i if isinstance(i, Literal) else URIRef(BASE + "iasp/" + i) for i in items])
        g.add((URIRef(collection), SKOS.memberList, head))
        return g

    def test_list_cells_are_named_in_order(self):
        from rdflib import URIRef
        from rdflib.namespace import RDF, SKOS
        from build import public
        out = set(public(self.graph(["front-matter", "part", "appendix"]), BASE + "iasp"))
        c = BASE + "iasp/collections/order"
        self.assertEqual(out, {
            (URIRef(c), SKOS.memberList, URIRef(c + "#1")),
            (URIRef(c + "#1"), RDF.first, URIRef(BASE + "iasp/front-matter")), (URIRef(c + "#1"), RDF.rest, URIRef(c + "#2")),
            (URIRef(c + "#2"), RDF.first, URIRef(BASE + "iasp/part")), (URIRef(c + "#2"), RDF.rest, URIRef(c + "#3")),
            (URIRef(c + "#3"), RDF.first, URIRef(BASE + "iasp/appendix")), (URIRef(c + "#3"), RDF.rest, RDF.nil)})

    def test_a_list_with_a_literal_or_another_vocabularys_collection_is_dropped(self):
        from rdflib import Literal
        from build import public
        self.assertEqual(set(public(self.graph(["part", Literal("x")]), BASE + "iasp")), set())
        self.assertEqual(set(public(self.graph(["part"], BASE + "other/collections/c"), BASE + "iasp")), set())

if __name__ == "__main__":
    unittest.main()
