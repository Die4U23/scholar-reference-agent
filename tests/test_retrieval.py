"""Regression checks for the dual-source candidate handoff."""

import io
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import urlsplit

from scholar_reference_agent.retrieval import collect


SEED = "doi:10.1000/target"


def openalex_paper(identifier, title, doi, author, day, arxiv=None):
    return {
        "id": f"https://openalex.org/{identifier}",
        "doi": f"https://doi.org/{doi}",
        "display_name": title,
        "publication_date": day,
        "publication_year": int(day[:4]),
        "ids": {"arxiv": arxiv} if arxiv else {},
        "authorships": [{"raw_author_name": author}],
        "locations": [],
    }


def semantic_paper(identifier, title, external_ids, day, author):
    return {"citingPaper": {
        "paperId": identifier,
        "title": title,
        "externalIds": external_ids,
        "publicationDate": day,
        "year": int(day[:4]),
        "authors": [{"name": author}],
        "openAccessPdf": None,
    }}


class RetrievalTests(unittest.TestCase):
    def run_collect(self, semantic_response, max_requests=10, sources=None):
        config = {
            "scholar": {"name": "Jane Doe"},
            "seed_works": [SEED],
            "scope": {
                "sources": sources or ["openalex", "semantic_scholar", "arxiv"],
                "start_date": "2024-01-01",
                "end_date": "2025-12-31",
                "max_representative_works": 1,
                "max_candidates_per_work": 3,
                "max_requests": max_requests,
                "max_model_calls": 10,
            },
        }
        verified = {
            "scholar_name": "Jane Doe",
            "identity_sources": [],
            "seeds": {SEED: {
                "publication_year": 2024,
                "first_public_date": "2024-05-28",
                "sources": [],
                "published_pdf": "https://example.org/target.pdf",
                "contributions": [],
                "selection_reason": "verified test seed",
                "keywords": ["topic model"],
            }},
        }
        target = openalex_paper("W1", "Target", "10.1000/target", "Doe, Jane", "2024-06-01", "2405.17978")
        original = openalex_paper("W2", "Related topic modeling", "10.1000/overlap", "Alice Example", "2025-02-09")
        calls = []

        def respond(request, timeout):
            url = request.full_url
            calls.append(url)
            parts = urlsplit(url)
            if parts.netloc == "api.semanticscholar.org":
                data = semantic_response(url)
            elif parts.path == "/works":
                data = {"results": [original], "meta": {"count": 1}}
            else:
                data = target
            return io.BytesIO(json.dumps(data).encode("utf-8"))

        with TemporaryDirectory() as temporary:
            output = Path(temporary) / "test-run"
            with patch("scholar_reference_agent.providers.urlopen", side_effect=respond):
                result = collect(config, verified, output)
            candidates = json.loads((output / "candidates.json").read_text(encoding="utf-8"))["items"]
            events = json.loads((output / "process.json").read_text(encoding="utf-8"))["items"]
        return result, candidates, events, calls

    def test_merge_ids_sources_dates_and_arxiv_fallback(self):
        response = {"next": 30, "data": [
            semantic_paper("s2-overlap", "Related topic modeling", {"DOI": "10.1000/OVERLAP", "ArXiv": "2502.01111"}, "2025-02-09", "Alice Example"),
            semantic_paper("s2-new", "New topic modeling study", {"ArXiv": "2503.01234v2"}, "2025-03-09", "Bob Example"),
            semantic_paper("s2-outside", "Later topic modeling study", {"ArXiv": "2602.01234"}, "2026-02-09", "Bob Example"),
        ]}
        result, candidates, events, calls = self.run_collect(lambda url: response)
        self.assertEqual(result["requests"], 3)
        self.assertIn("ARXIV:2405.17978/citations", calls[-1])
        self.assertEqual([row["citing_paper"]["work_id"] for row in candidates],
                         ["arxiv:2503.01234", "doi:10.1000/overlap"])
        self.assertEqual(candidates[0]["citing_paper"]["versions"][0]["url"], "https://arxiv.org/pdf/2503.01234")
        overlap = candidates[1]
        self.assertEqual(overlap["citing_paper"]["ids"]["s2"], "s2-overlap")
        self.assertEqual({ref["provider"] for ref in overlap["citation_sources"]}, {"openalex", "semantic_scholar"})
        self.assertEqual(events[-1]["metrics"]["unique_count"], 3)
        self.assertEqual(events[-1]["metrics"]["excluded_count"], 1)
        self.assertIn("offset 为 30", events[0]["detail"])

    def test_rate_limited_supplement_keeps_primary_results(self):
        def rate_limited(url):
            raise HTTPError(url, 429, "Too Many Requests", {"Retry-After": "60"}, None)

        result, candidates, events, _ = self.run_collect(rate_limited)
        self.assertEqual(result["requests"], 3)
        self.assertEqual(len(candidates), 1)
        self.assertEqual(events[0]["outcome"], "failed")
        self.assertIn("429", events[0]["detail"])
        self.assertEqual(events[-1]["outcome"], "ok")

    def test_exhausted_budget_skips_optional_supplement(self):
        result, candidates, events, calls = self.run_collect(self.fail, max_requests=2)
        self.assertEqual(result["requests"], len(calls))
        self.assertEqual(len(candidates), 1)
        self.assertEqual(events[0]["outcome"], "skipped")

    def test_arxiv_lookup_404_falls_back_to_doi(self):
        def fallback(url):
            if "/ARXIV:" in url:
                raise HTTPError(url, 404, "Not Found", {}, None)
            self.assertIn("/DOI:10.1000%2Ftarget/citations?", url)
            return {"data": []}

        with patch("scholar_reference_agent.providers.sleep"):
            result, candidates, events, _ = self.run_collect(fallback)
        self.assertEqual(result["requests"], 4)
        self.assertEqual(len(candidates), 1)
        self.assertEqual(events[0]["outcome"], "ok")

    def test_openalex_only_configuration_makes_no_supplement_request(self):
        result, candidates, events, _ = self.run_collect(self.fail, sources=["openalex"])
        self.assertEqual(result["requests"], 2)
        self.assertEqual(len(candidates), 1)
        self.assertEqual([event["action"] for event in events], ["retrieval_finished"])


if __name__ == "__main__":
    unittest.main()
