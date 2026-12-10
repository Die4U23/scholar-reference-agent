import unittest

from scholar_reference_agent.assessment.contexts import original_quote
from scholar_reference_agent.assessment.semantics import candidate_claims, classify, condition_applies


def fragment(text, target="Target", fid="paragraph"):
    return {"fragment_id": fid, "citation_marker": target, "context": text,
            "version_id": "pdf", "locator": {"page": 2, "section": "Results"}}


def judgment(text, quote, label, target="Target"):
    return classify(fragment(text, target), original_quote(quote, text), label)[0]


class PredicateEvidenceTests(unittest.TestCase):
    def test_irrelevant_adverbial_and_unique_token_offsets(self):
        text = "Target was excellent during recalibration. Other failed during calibration."
        span = original_quote("calibration", text)
        self.assertEqual(text[:span.start], "Target was excellent during recalibration. Other failed during ")
        with self.assertRaises(ValueError):
            classify(fragment(text), span, "explicit_praise")
        with self.assertRaises(ValueError):
            judgment("We adopted Target during calibration.", "calibration", "method_adoption")

    def test_passive_losses_and_other_entity_modifiers(self):
        for verb in ("outperformed", "surpassed", "beaten"):
            text = f"Target was {verb} by Altair."
            with self.subTest(verb=verb):
                with self.assertRaises(ValueError):
                    judgment(text, text, "explicit_praise")
                self.assertEqual(judgment(text, text, "criticism"), "criticism")
        for inferior in ("inferior to", "worse than"):
            text = f"We found Target {inferior} the highly effective Altair."
            with self.subTest(inferior=inferior):
                with self.assertRaises(ValueError):
                    judgment(text, "highly effective Altair", "explicit_praise")
                self.assertEqual(judgment(text, text, "criticism"), "criticism")

    def test_passive_positive_target_and_numeric_reference(self):
        for verb in ("shown", "found", "observed"):
            text = f"FASTopic is {verb} to produce more coherent topics than LDA."
            with self.subTest(verb=verb):
                self.assertEqual(judgment(text, "produce more coherent topics", "explicit_praise", "FASTopic"),
                                 "explicit_praise")
        text = "[12] achieves strong coherence on biomedical abstracts."
        self.assertEqual(judgment(text, "achieves strong coherence", "explicit_praise", "[12]"),
                         "explicit_praise")

    def test_stance_and_neutral_fact(self):
        for verb in ("dispute", "challenge", "refute", "question"):
            text = f"We {verb} the claim that Target is excellent."
            with self.subTest(verb=verb), self.assertRaises(ValueError):
                judgment(text, "Target is excellent", "explicit_praise")
        with self.assertRaises(ValueError):
            judgment("Other researchers claimed that Target is excellent.", "excellent", "explicit_praise")
        for text in ("Chen reported that Target is excellent.", "Target is excellent according to Chen.",
                     "Target was tested alongside the highly effective Altair."):
            with self.subTest(text=text), self.assertRaises(ValueError):
                judgment(text, "excellent" if "excellent" in text else "highly effective Altair", "explicit_praise")
        with self.assertRaises(ValueError):
            judgment("Target was evaluated in March.", "evaluated in March", "criticism")

    def test_refused_expected_and_next_release(self):
        for construction in ("declined to adopt", "refused to adopt", "chose not to adopt",
                             "decided against adopting", "opted not to adopt", "refrained from adopting"):
            text = f"We {construction} Target."
            with self.subTest(action=construction):
                self.assertEqual(judgment(text, text, "method_adoption"), "background_mention")
        for subject in ("The next release", "The upcoming release"):
            for auxiliary in ("is expected to", "is slated to", "is scheduled to", "is intended to"):
                text = f"{subject} {auxiliary} incorporate Target."
                with self.subTest(subject=subject, aux=auxiliary):
                    self.assertEqual(judgment(text, "incorporate Target", "method_adoption"), "background_mention")

    def test_concessives_and_coreference_without_competitors(self):
        for opening in ("While", "Although", "Whereas"):
            text = f"{opening} LDA struggles on short texts, Target remains stable and accurate."
            with self.subTest(opening=opening):
                self.assertEqual(judgment(text, "stable and accurate", "explicit_praise"), "explicit_praise")
        for pronoun in ("It", "This method", "This approach", "The model"):
            text = f"We evaluate Target on X. {pronoun} significantly reduces noise."
            with self.subTest(pronoun=pronoun):
                self.assertEqual(judgment(text, "reduces noise", "explicit_praise"), "explicit_praise")
                with self.assertRaises(ValueError):
                    judgment(text.replace("Target on", "Target and Altair on"), "reduces noise", "explicit_praise")

    def test_general_measurement_condition_and_neutral_spectral_claims(self):
        text = ("BrineLens accurately reconstructed weak diffraction rings. "
                "BrineLens underestimated grain-boundary voids. "
                "Throughout this trial every BrineLens measurement was collected at 12 kelvin. "
                "BrineLens was even more informative, and contained less noise when reconstructing spectra.")
        frag = fragment(text, "BrineLens")
        rating = original_quote("accurately reconstructed weak diffraction rings", text)
        setting = original_quote("at 12 kelvin", text)
        self.assertTrue(condition_applies(frag, setting, frag, rating, [frag]))
        findings = candidate_claims(frag)
        self.assertEqual([label for _, label in findings], ["explicit_praise", "criticism", "explicit_praise"])
        for span, label in findings:
            self.assertNotIn("主题", classify(frag, span, label)[1])
        # Same section, a separate experiment, wrong applicability.
        other = text.replace("Throughout this trial", "In a separate trial")
        other_frag = fragment(other, "BrineLens")
        self.assertFalse(condition_applies(other_frag, original_quote("at 12 kelvin", other), other_frag,
                                           original_quote(rating.exact_text, other), [other_frag]))
        numbered = "BrineLens was accurate in Trial 2. In Trial 2, the temperature was fixed at 12 kelvin."
        numbered_frag = fragment(numbered, "BrineLens")
        self.assertTrue(condition_applies(numbered_frag, original_quote("at 12 kelvin", numbered), numbered_frag,
                                          original_quote("was accurate", numbered), [numbered_frag]))

    def test_reconstruction_modifier_only_qualifies_its_own_observation(self):
        text = ("BrineLens accurately reconstructed weak diffraction rings. "
                "Throughout this trial every BrineLens measurement was collected at 12 kelvin. "
                "BrineLens underestimated grain-boundary voids. "
                "BrineLens contained less noise when reconstructing spectra.")
        frag = fragment(text, "BrineLens")
        trial, modifier = [original_quote(q, text) for q in ("at 12 kelvin", "when reconstructing spectra")]
        for q in ("accurately reconstructed", "underestimated grain-boundary voids", "contained less noise"):
            with self.subTest(q=q):
                span = original_quote(q, text)
                self.assertTrue(condition_applies(frag, trial, frag, span, [frag]))
                self.assertEqual(condition_applies(frag, modifier, frag, span, [frag]), q == "contained less noise")
