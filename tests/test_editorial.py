import sys
import unittest
from pathlib import Path

from rdflib import Graph, Literal, Namespace, URIRef
from rdflib.namespace import DCTERMS, RDFS, SKOS

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from editorial import reader_resources, editorial_marker, resource_text, render_markdown
from build import public
from pages import environment

BASE = "https://id.linkcite.org/"
NODE = URIRef(BASE + "dehumanization/patterns/example")
PC = Namespace(BASE + "dehumanization/patterns/vocab#")


class EditorialTests(unittest.TestCase):
    def setUp(self):
        self.graph = Graph()
        self.graph.add((NODE, SKOS.prefLabel, Literal("Example", lang="en")))
        self.graph.add((NODE, SKOS.definition, Literal("Exact definition <b>literal</b>", lang="en")))
        self.graph.add((NODE, DCTERMS.description, Literal("Exact definition <b>literal</b>", lang="en")))
        self.graph.add((NODE, SKOS.scopeNote, Literal("A scope note")))
        self.graph.add((NODE, SKOS.definition, Literal("French text", lang="fr")))
        self.graph.add((NODE, PC.bodyMarkdown, Literal("PRIVATE BODY")))
        self.graph.add((NODE, PC.editorialNote, Literal("PRIVATE NOTE")))

    def test_filter_and_reader_text(self):
        filtered = Graph()
        for triple in public(self.graph, BASE + "dehumanization/patterns"):
            filtered.add(triple)
        self.assertIn((NODE, SKOS.scopeNote, Literal("A scope note")), filtered)
        self.assertFalse(list(filtered.objects(NODE, PC.bodyMarkdown)))
        self.assertFalse(list(filtered.objects(NODE, PC.editorialNote)))
        ctx = resource_text(filtered, str(NODE))
        self.assertEqual(ctx["definitions"], ["Exact definition <b>literal</b>"])
        self.assertEqual(ctx["descriptions"], [])
        self.assertEqual(ctx["scope_notes"], ["A scope note"])
        html = environment().get_template("_resource-content.html.j2").render(
            **ctx, editorial_iri=str(NODE))
        self.assertIn("&lt;b&gt;literal&lt;/b&gt;", html)
        self.assertIn(str(editorial_marker(str(NODE))), html)
        self.assertNotIn("PRIVATE", html)

    def test_empty_content(self):
        ctx = resource_text(Graph(), str(NODE))
        html = environment().get_template("_resource-content.html.j2").render(**ctx, editorial_iri=str(NODE))
        marker, link = html.strip().split("\n")
        self.assertEqual(marker, str(editorial_marker(str(NODE))))
        # Hidden for visitors; the editor's hint cookie reveals it. Fragment IRIs keep their #.
        self.assertEqual(link, '<p class="edit-link" hidden><a href="https://id-editorial.linkcite.org/admin'
                               '?iri=https%3A//id.linkcite.org/dehumanization/patterns/example">Edit</a></p>')
        fragment = environment().get_template("_resource-content.html.j2").render(
            **ctx, editorial_iri=BASE + "dehumanization/patterns/vocab#AntiPattern")
        self.assertIn("?iri=https%3A//id.linkcite.org/dehumanization/patterns/vocab%23AntiPattern", fragment)

    def test_editorial_sanitization(self):
        html = str(render_markdown('## Heading\n\n[bad](javascript:alert(1))\n\n'
                                   '<img src="/assets/example.png" onerror="alert(1)">'
                                   '<script>alert(1)</script>'))
        self.assertIn("<h2>Heading</h2>", html)
        self.assertIn('src="/assets/example.png"', html)
        self.assertNotIn("javascript:", html)
        self.assertNotIn("onerror=", html)
        self.assertNotIn("<script", html)

    def test_slash_and_hash_registry(self):
        doc = URIRef(BASE + "dehumanization/patterns/vocab")
        term = URIRef(str(doc) + "#AntiPattern")
        self.graph.add((doc, RDFS.label, Literal("Vocabulary")))
        self.graph.add((term, RDFS.label, Literal("Anti-pattern")))
        self.graph.add((URIRef("https://elsewhere.example/test"), RDFS.label, Literal("external")))
        self.assertEqual(reader_resources(self.graph, BASE),
                         {str(NODE): "Example", str(doc): "Vocabulary", str(term): "Anti-pattern"})
        self.assertNotEqual(editorial_marker(str(NODE)), editorial_marker(str(term)))


class GenericLinksTests(unittest.TestCase):
    """A generic page links down into its vocabulary even when the data states only the upward links."""

    def setUp(self):
        from editorial import generic_context
        iasp = Namespace(BASE + "iasp/")
        self.iasp, self.links_of = iasp, lambda n: [(l["relation"], l["label"]) for l in generic_context(self.graph, str(n))["resource_links"]]
        g = self.graph = Graph()
        for slug in ("delivery-role", "note", "sidebar"):
            g.add((iasp[slug], SKOS.prefLabel, Literal(slug)))
        g.add((iasp.scheme, SKOS.hasTopConcept, iasp["delivery-role"]))
        g.add((iasp.note, SKOS.broader, iasp["delivery-role"]))
        g.add((iasp.sidebar, SKOS.broader, iasp["delivery-role"]))
        g.add((iasp["collections/core"], SKOS.member, iasp.note))
        g.add((iasp["collections/core"], SKOS.prefLabel, Literal("Core")))
        g.add((iasp.note, SKOS.closeMatch, URIRef("https://www.w3.org/TR/dpub-aria-1.1/#doc-note")))

    def test_scheme_links_to_its_top_concepts(self):
        self.assertEqual(self.links_of(self.iasp.scheme), [("Top concept", "delivery-role")])

    def test_narrower_terms_from_their_broader_links(self):
        self.assertEqual(self.links_of(self.iasp["delivery-role"]), [("Narrower", "note"), ("Narrower", "sidebar")])

    def test_term_links_up_to_its_collections_and_out_to_matches(self):
        self.assertEqual(self.links_of(self.iasp.note), [
            ("Broader", "delivery-role"),
            ("Close match", "https://www.w3.org/TR/dpub-aria-1.1/#doc-note"),
            ("Member of", "Core")])


    def test_close_match_stated_from_the_other_side(self):
        self.graph.add((URIRef("https://example.org/aside"), SKOS.closeMatch, self.iasp.sidebar))
        self.assertEqual(self.links_of(self.iasp.sidebar), [
            ("Broader", "delivery-role"), ("Close match", "https://example.org/aside")])

    def test_scheme_lists_its_collections_and_datatypes(self):
        from rdflib.namespace import RDF
        pandoc = self.iasp["datatypes/pandoc-class"]
        self.graph.add((self.iasp.scheme, RDF.type, SKOS.ConceptScheme))
        self.graph.add((self.iasp["collections/core"], RDF.type, SKOS.Collection))
        self.graph.add((pandoc, RDF.type, RDFS.Datatype))
        self.graph.add((pandoc, RDFS.label, Literal("Pandoc class token")))
        self.graph.add((URIRef(BASE + "other/collections/x"), RDF.type, SKOS.Collection))  # another vocabulary's
        self.assertEqual(self.links_of(self.iasp.scheme)[-2:], [("Collection", "Core"), ("Datatype", "Pandoc class token")])

    def test_notation_links_to_its_datatype_here_and_is_plain_otherwise(self):
        from editorial import generic_context
        pandoc = self.iasp["datatypes/pandoc-class"]
        self.graph.add((pandoc, RDFS.label, Literal("Pandoc class token")))
        self.graph.add((self.iasp.note, SKOS.notation, Literal("note", datatype=pandoc)))
        self.graph.add((self.iasp.sidebar, SKOS.notation, Literal("SB")))
        notation = lambda n: [(l["iri"], l["label"]) for l in generic_context(self.graph, str(n))["resource_links"] if l["relation"] == "Notation"]
        self.assertEqual(notation(self.iasp.note), [(str(pandoc), "note (Pandoc class token)")])
        self.assertEqual(notation(self.iasp.sidebar), [(None, "SB")])
        undescribed = Literal("aside", datatype=self.iasp["datatypes/undescribed"])  # under the site, but no page
        self.graph.add((self.iasp["delivery-role"], SKOS.notation, undescribed))
        self.assertEqual(notation(self.iasp["delivery-role"]), [(None, "aside")])

if __name__ == "__main__":
    unittest.main()
