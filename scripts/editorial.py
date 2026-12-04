import re
from base64 import urlsafe_b64encode

import bleach
import markdown
from markupsafe import Markup
from rdflib import Literal, URIRef
from rdflib.namespace import DCTERMS, RDF, RDFS, SKOS

# The editorial service's public hostname (Cloudflare Access). Its /admin page sets the
# EDITOR_HINT_COOKIE on .linkcite.org, which reader pages check to show their Edit links.
EDITOR_URL = "https://id-editorial.linkcite.org/admin"
EDITOR_HINT_COOKIE = "linkcite_editor"
# A datatype under this site has its own page, so a notation of that type links to it.
SITE = "https://id.linkcite.org/"
SEGMENT = re.compile(r"[A-Za-z0-9][A-Za-z0-9._~-]*")
TAGS = {"p", "h2", "h3", "h4", "h5", "h6", "strong", "em", "b", "i", "a",
        "ul", "ol", "li", "blockquote", "pre", "code", "hr", "br",
        "table", "thead", "tbody", "tr", "th", "td", "img", "sup", "sub",
        "dl", "dt", "dd", "del"}
ATTRS = {"a": ["href", "title"], "img": ["src", "alt", "title"],
         "ol": ["start"], "code": ["class"], "th": ["align"], "td": ["align"]}


def render_markdown(text):
    # The page shell owns h1. Drop executable HTML, unsafe URLs and event attributes.
    html = markdown.markdown(text, extensions=["extra", "sane_lists"])
    return Markup(bleach.clean(html, tags=TAGS, attributes=ATTRS,
                              protocols={"http", "https", "mailto"}, strip=True))


def editorial_marker(iri):
    """Opaque marker to be replaced once by the public reader plugin."""
    encoded = urlsafe_b64encode(iri.encode("utf-8")).decode("ascii")
    return Markup(f"<!--LINKCITE-EDITORIAL:{encoded}-->")


def reader_resources(graph, base):
    resources = {}
    for node in set(graph.subjects()):
        iri = str(node)
        if not isinstance(node, URIRef) or not iri.startswith(base):
            continue
        if (node, RDF.first, None) in graph:  # a cell of an ordered collection's member list
            continue
        document, _, fragment = iri[len(base):].partition("#")
        if not all(SEGMENT.fullmatch(p) for p in document.split("/")) or (
                fragment and not SEGMENT.fullmatch(fragment)):
            continue
        resources[iri] = generic_context(graph, iri)["label"]
    return resources


def english_literals(graph, node, predicate):
    return sorted({str(v) for v in graph.objects(node, predicate)
                   if isinstance(v, Literal) and str(v).strip()
                   and (not v.language or v.language.lower().split("-")[0] == "en")})


def resource_text(graph, iri):
    """Select exact public English RDF literals, never invent or paraphrase prose."""
    node = URIRef(iri)
    seen = set()
    result = {}
    for key, predicate in (("definitions", SKOS.definition),
                           ("descriptions", DCTERMS.description),
                           ("comments", RDFS.comment),
                           ("scope_notes", SKOS.scopeNote)):
        values = [v for v in english_literals(graph, node, predicate) if v not in seen]
        result[key] = values
        seen.update(values)
    return result


def member_list(graph, node):
    """The items of node's skos:memberList, in order; empty if it has none or the list is broken."""
    items, cell, seen = [], graph.value(node, SKOS.memberList), set()
    while cell is not None and cell != RDF.nil and cell not in seen:
        seen.add(cell)
        first = graph.value(cell, RDF.first)
        if first is None:
            return []
        items.append(first)
        cell = graph.value(cell, RDF.rest)
    return items if cell == RDF.nil else []


def generic_context(graph, iri):
    node = URIRef(iri)
    def label(n):
        for predicate in (SKOS.prefLabel, RDFS.label, DCTERMS.title):
            values = english_literals(graph, n, predicate)
            if values:
                return values[0]
        return str(n).rsplit("#", 1)[-1].rsplit("/", 1)[-1]

    # Each relation reads its predicate forwards and, where a vocabulary may state only the other
    # direction, its inverse backwards: a scheme often has only skos:broader, so a term's narrower
    # terms are the ones whose broader is this term, and a collection's members say nothing of it.
    # Without the inverses a page has no way down into its vocabulary.
    links = []
    for name, forward, backward in (("Type", RDF.type, None), ("Scheme", SKOS.inScheme, None),
                                    ("Top concept", SKOS.hasTopConcept, SKOS.topConceptOf),
                                    ("Broader", SKOS.broader, SKOS.narrower),
                                    ("Narrower", SKOS.narrower, SKOS.broader),
                                    ("Related", SKOS.related, SKOS.related),
                                    ("Close match", SKOS.closeMatch, SKOS.closeMatch),
                                    ("Member", SKOS.member, None), ("Member of", None, SKOS.member),
                                    ("Defined by", RDFS.isDefinedBy, None), ("License", DCTERMS.license, None)):
        others = set(graph.objects(node, forward)) if forward else set()
        if backward:
            others |= set(graph.subjects(backward, node))
        others = [o for o in others if isinstance(o, URIRef) and str(o).startswith(("https://", "http://"))]
        # A match elsewhere is named by its IRI: its last segment alone (#appendix) is ambiguous.
        name_of = str if name in ("Close match", "License") else label
        # In IRI order, which keeps coded terms (df5-2.1, df5-2.2, …) in their order; an ordered
        # collection's members in its list's order.
        others = sorted(others, key=str)
        if name == "Member":
            order = {item: i for i, item in enumerate(member_list(graph, node))}
            others.sort(key=lambda o: order.get(o, len(order)))
        for other in others:
            links.append({"relation": name, "iri": str(other), "label": name_of(other)})
    # A scheme's concept sets and datatypes, published under its vocabulary's path (/iasp/collections/…,
    # /iasp/datatypes/…), are linked from no concept; the scheme's page is where readers find them.
    # Only a vocabulary's own <path>/scheme: other schemes in the same folder (the patterns' kinds,
    # scopes and types) don't own what sits beside them.
    if (node, RDF.type, SKOS.ConceptScheme) in graph and iri.endswith("/scheme"):
        vocabulary = iri.rsplit("/", 1)[0] + "/"
        for name, types in (("Collection", (SKOS.Collection, SKOS.OrderedCollection)), ("Datatype", (RDFS.Datatype,))):
            found = {s for t in types for s in graph.subjects(RDF.type, t)
                     if isinstance(s, URIRef) and str(s).startswith(vocabulary)}
            for other in sorted(found, key=str):
                links.append({"relation": name, "iri": str(other), "label": label(other)})
    # A notation is shown with its datatype, linked when the datatype has a page here (class-token).
    for value in sorted(graph.objects(node, SKOS.notation), key=str):
        if isinstance(value, Literal):
            datatype = value.datatype
            # Only a datatype described here has a page; another IRI under the site would be a dead link.
            if datatype and str(datatype).startswith(SITE) and (datatype, None, None) in graph:
                links.append({"relation": "Notation", "iri": str(datatype), "label": f"{value} ({label(datatype)})"})
            else:
                links.append({"relation": "Notation", "iri": None, "label": str(value)})
    return {"iri": iri, "label": label(node), "resource_links": links}
