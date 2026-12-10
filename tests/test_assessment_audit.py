"""Pre-integration regressions for source quotes, reassessment and the D handoff."""

import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.error import HTTPError

from scholar_reference_agent.assessment import Budget, assess_run, read_anchor
from scholar_reference_agent.assessment.__main__ import main
from scholar_reference_agent.assessment.contexts import JsonContexts, envelope
from scholar_reference_agent.assessment.models import OpenAICompatibleModel, claim


def fragment(fid, text, section="Methods", quote=None):
    return {"fragment_id": fid, "version_id": "pdf", "context": text,
            "quote": quote or text, "citation_marker": "Target", "matched_reference": "Target (2024).",
            "locator": {"section": section, "page": 5, "paragraph": None}}


def record(citing, *fragments):
    return {"target_work_id": "doi:target", "citing_work_id": citing, "detail": "",
            "status": "located", "versions": [{"version_id": "pdf", "url": "https://example.org/p.pdf",
                                               "format": "pdf", "kind": "published"}],
            "fragments": list(fragments)}


def proposal(claims, section=None):
    return {"claims": claims, "expand_section": section, "reason": "核对实验用途" if section else ""}


def wire(payload):
    return io.BytesIO(json.dumps({"choices": [{"message": {"content": json.dumps(payload)}}]}).encode())


class AuditTests(unittest.TestCase):
    def test_model_cannot_publish_personal_endorsement(self):
        f = fragment("Q", "Target achieved outstanding accuracy.")
        assertion = claim(f, "explicit_praise", finding="Prof. A personally endorses Target.")
        model = Mock(propose=Mock(return_value=proposal([assertion])))
        item, = assess_run(JsonContexts(envelope("audit", [record("p", f)])),
                           model, Budget(0, 1)).evidence["items"]
        self.assertEqual(item["decision"], "included")
        self.assertIn("施引论文作者团队", item["assessment"])
        self.assertNotIn("Prof. A", item["assessment"])
        self.assertEqual(item["author_checks"], [])

    def test_extension_proposal_exports_only_the_v1_label(self):
        f = fragment("Q", "We extended Target.")
        c = dict(claim(f, "extension"), label="work_extension")
        run = assess_run(JsonContexts(envelope("audit", [record("p", f)])),
                         Mock(propose=Mock(return_value=proposal([c]))), Budget(0, 1))
        self.assertEqual(run.evidence["items"][0]["labels"], ["extension"])

    def test_nonlexical_ambiguous_and_cross_paragraph_quotes(self):
        for text, quote in (("A. B.", "."), ("We used the model.", "the"), ("x123.", "123"),
                            ("used Target, then used Target", "used Target"),
                            ("used   Target and used Target.", "used Target"),
                            ("We used\n\nTarget here.", "used Target"),
                            ("We used\n\nTarget here.", "used\n\nTarget")):
            with self.subTest(text=text, quote=quote):
                f = fragment("F", text)
                with self.assertRaises(ValueError):
                    read_anchor(claim(f, "method_adoption", quote), {"F": f})

    def test_layout_whitespace_maps_to_original_and_locator_defaults(self):
        f = fragment("F", "We used\n Target for evaluation.")
        c = claim(f, "method_adoption", "used Target")
        c["locator"] = {"section": "Methods", "page": 5}
        run = assess_run(JsonContexts(envelope("audit", [record("p", f)])),
                         Mock(propose=Mock(return_value=proposal([c]))), Budget(0, 1))
        item, = run.evidence["items"]
        self.assertEqual(item["decision"], "included")
        published = run.contexts["items"][0]["fragments"][-1]
        self.assertEqual(published["quote"], "used\n Target")
        self.assertEqual(published["locator"], f["locator"])

    def test_online_null_expansion_selects_results_over_appendix(self):
        initial = fragment("B", "We compared Target as a baseline.")
        result = fragment("R", "We adopted Target as our encoder.", "Results")
        appendix = fragment("A", "We describe Target.", "Appendix")
        src = JsonContexts(envelope("audit", [record("p", initial)]),
                           envelope("audit", [record("p", appendix, result)]))
        model = OpenAICompatibleModel("https://example.invalid", "mock", "fake")
        replies = [wire(proposal([claim(initial, "baseline_comparison")])),
                   wire(proposal([claim(initial, "baseline_comparison"), claim(result, "method_adoption")]))]
        with patch.object(model._opener, "open", side_effect=replies) as send:
            run = assess_run(src, model, Budget(4, 2))
        self.assertEqual(send.call_count, 2)
        self.assertEqual(run.evidence["items"][0]["decision"], "included")
        event, = [e for e in run.events["items"] if e["action"] == "expand_context"]
        self.assertIn("Results", event["detail"])
        self.assertTrue(event["trigger"])

    def test_longer_comparator_quote_replaces_prior_claim(self):
        first = fragment("B", "We used Target exclusively as a comparator.")
        extra = fragment("R", "We report baseline comparisons.", "Results")
        src = JsonContexts(envelope("audit", [record("p", first)]),
                           envelope("audit", [record("p", extra)]))
        replies = [proposal([claim(first, "method_adoption", "used Target")], "Results"),
                   proposal([claim(first, "baseline_comparison", "used Target exclusively as a comparator")])]
        run = assess_run(src, Mock(propose=Mock(side_effect=replies)), Budget(0, 2))
        item, = run.evidence["items"]
        self.assertEqual((item["decision"], item["labels"]), ("filtered", ["baseline_comparison"]))
        self.assertEqual(len(item["fragment_ids"]), 1)
        self.assertIn("used Target exclusively as a comparator", item["assessment"])

    def test_full_reassessment_can_withdraw_all_supported_claims(self):
        first = fragment("B", "We used Target as our encoder.")
        extra = fragment("R", "Erratum: attribution uncertain.", "Results")
        src = JsonContexts(envelope("audit", [record("p", first)]),
                           envelope("audit", [record("p", extra)]))
        model = Mock(propose=Mock(side_effect=[proposal([claim(first, "method_adoption")], "Results"),
                                               proposal([])]))
        run = assess_run(src, model, Budget(0, 2))
        item, = run.evidence["items"]
        self.assertEqual([e["outcome"] for e in run.events["items"]], ["ok", "ok", "stopped"])
        self.assertEqual((item["decision"], item["labels"], item["fragment_ids"]), ("unknown", [], []))

    def test_cli_exports_success_failed_expansion_and_following_pair(self):
        good = fragment("G", "We used Target as our encoder.")
        baseline = fragment("B", "We compared Target as a baseline.")
        extra = fragment("R", "We report results for Target.", "Results")
        last = fragment("L", "We adopted Target as our encoder.")
        provider = OpenAICompatibleModel("https://example.invalid", "mock", "fake")
        replies = [wire(proposal([claim(good, "method_adoption")])),
                   wire(proposal([claim(baseline, "baseline_comparison")])),
                   HTTPError("https://example.invalid", 503, "unavailable", {}, None),
                   wire(proposal([claim(last, "method_adoption")]))]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src, pool, out = root / "input.json", root / "extra.json", root / "out"
            src.write_text(json.dumps(envelope("audit", [record("p1", good), record("p2", baseline),
                                                        record("p3", last)])), encoding="utf-8")
            pool.write_text(json.dumps(envelope("audit", [record("p2", extra)])), encoding="utf-8")
            argv = ["assessment", str(src), "--expansions", str(pool), "--output", str(out),
                    "--model-calls", "5", "--model", "mock"]
            with (patch.object(sys, "argv", argv),
                  patch.dict(os.environ, OPENAI_API_KEY="fake", OPENAI_BASE_URL="https://example.invalid"),
                  patch("scholar_reference_agent.assessment.__main__.OpenAICompatibleModel", return_value=provider),
                  patch.object(provider._opener, "open", side_effect=replies) as send,
                  patch("sys.stdout", new_callable=io.StringIO)):
                main()
            evidence, contexts, events = [
                json.loads((out / name).read_text(encoding="utf-8"))["items"]
                for name in ("evidence.json", "contexts.json", "assessment-events.json")]
        self.assertEqual([e["decision"] for e in evidence], ["included", "unknown", "included"])
        self.assertEqual(evidence[1]["context_status"], "located")
        self.assertIn("503", evidence[1]["assessment"])
        self.assertEqual([c["citing_work_id"] for c in contexts], ["p1", "p2", "p3"])
        failed, = [e for e in events if e["outcome"] == "failed"]
        self.assertEqual((failed["action"], failed["metrics"]["model_calls_used"],
                          failed["budget_remaining"]["model_calls"]), ("expand_context", 1, 2))
        spent = sum(e["metrics"]["model_calls_used"] for e in events)
        self.assertEqual(spent, send.call_count)
        self.assertEqual(spent, 5 - events[-1]["budget_remaining"]["model_calls"])
