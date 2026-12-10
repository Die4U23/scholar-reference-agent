"""Regression checks for author identity and the seed-free shortlist."""

import unittest

from scholar_reference_agent.discovery import discover_representatives, resolve_author


def author(identifier, institution="Target University", orcid=None):
    return {
        "id": f"https://openalex.org/{identifier}",
        "display_name": "Jane Doe",
        "orcid": orcid,
        "last_known_institutions": [{"display_name": institution}],
    }


def work(identifier, title, doi, author_id, when="2024-07-18"):
    return {
        "id": f"https://openalex.org/{identifier}",
        "display_name": title,
        "doi": f"https://doi.org/{doi}",
        "publication_date": when,
        "publication_year": 2024,
        "authorships": [{"author": {
            "display_name": "Jane Doe",
            "id": f"https://openalex.org/{author_id}" if author_id else None,
        }}],
        "locations": [{"is_oa": True, "pdf_url": "https://example.org/paper.pdf"}],
        "type": "conference-paper",
    }


class DiscoveryTests(unittest.TestCase):
    def test_anchor_resolves_same_name_and_institution(self):
        candidates = {"results": [author("A1"), author("A2", "Former University")]}
        scholar = {"name": "Jane Doe", "affiliation": "Target University"}
        selected, detail, total = resolve_author(
            candidates, scholar, {"affiliation_aliases": ["Former University"]}, ["A2"],
        )
        self.assertEqual(selected["id"], "https://openalex.org/A2")
        self.assertEqual(total, 2)
        self.assertIn("已核验代表作", detail)

    def test_equal_evidence_and_wrong_orcid_are_not_silently_accepted(self):
        candidates = {"results": [author("A1"), author("A2")]}
        scholar = {"name": "Jane Doe", "affiliation": "Target University"}
        with self.assertRaisesRegex(ValueError, "缺少唯一"):
            resolve_author(candidates, scholar, {}, [])
        with self.assertRaisesRegex(ValueError, "ORCID 未匹配"):
            resolve_author(candidates, {**scholar, "orcid": "0000-0001-1111-1111"}, {}, ["A1"])

    def test_discovery_recovers_missing_graph_id_and_excludes_polluted_profile(self):
        anchor = work("W1", "Registry confirmed method", "10.1000/anchor", "A1")
        missing = work("W2", "Method with missing graph identity", "10.1000/missing", None)
        discovered = work("W3", "Discovered method", "10.1000/discovered", "A1")
        unrelated = work("W4", "Unrelated chemistry article", "10.1000/unrelated", "A1")
        sources = {
            "provider": "openalex", "url": "https://api.openalex.org/works", "retrieved_at": "2026-12-10T00:00:00Z",
        }

        class Client:
            budget = None

            def __init__(self):
                self.budget = self

            def fetch(self, provider, url, *, html=False):
                self.requested_page = html
                body = (
                    "<p>Registry confirmed method</p><p>Method with missing graph identity</p>"
                    "<p>Discovered method</p><script>Unrelated chemistry article</script>"
                )
                return body, {**sources, "provider": provider, "url": url}

            def author_candidates(self, name, orcid):
                return {"results": [author("A2"), author("A1")]}, sources

            def author_works(self, identifier, start, end):
                self.resolved_id = identifier
                return {"results": [anchor, unrelated, discovered]}, sources

            def get(self, identifier, **params):
                return (missing if identifier.endswith("/missing") else anchor), sources

        config = {
            "scholar": {"name": "Jane Doe", "affiliation": "Target University"},
            "scope": {"start_date": "2024-01-01", "end_date": "2025-12-31", "max_representative_works": 3},
        }
        evidence = {"first_public_date": "2024-06-18", "publication_year": 2024, "sources": []}
        verified = {
            "publication_pages": [{"provider": "registry", "url": "https://example.org/publications"}],
            "seeds": {"doi:10.1000/anchor": evidence, "doi:10.1000/missing": evidence},
        }
        client = Client()
        selected, source_refs, notes = discover_representatives(client, config, verified)
        self.assertTrue(client.requested_page)
        self.assertEqual(client.resolved_id, "A1")
        self.assertEqual({row[0]["id"] for row in selected}, {anchor["id"], missing["id"], discovered["id"]})
        self.assertIn("ID 缺失", next(row[3] for row in selected if row[0] == missing))
        self.assertEqual(notes["works_reviewed"], 4)
        self.assertIn("W4", notes["selection_reason"])
        self.assertTrue(any(ref["provider"] == "registry" for ref in source_refs))
