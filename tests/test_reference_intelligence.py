import unittest

from engine.reference_intelligence import (
    analyze_reference_text,
    build_reference_analysis_prompt,
)


class ReferenceIntelligenceTests(unittest.TestCase):
    def test_detects_multiple_candidate_signals_without_claiming_classification(self):
        text = (
            "POV: when you say everything is fine. "
            "Yeah right, tentu saja hebat sekali. Wkwk, meme template."
        )
        result = analyze_reference_text(text, title="Sample", source_type="video", transcript_supplied=True)
        signals = result["lexical_signals"]
        self.assertIn("humor", signals)
        self.assertIn("sarcasm_irony", signals)
        self.assertIn("meme_culture", signals)
        self.assertEqual(result["analysis_state"], "text_signals_only")
        self.assertEqual(result["text_basis"], "supplied_transcript")
        self.assertEqual(signals["sarcasm_irony"]["status"], "candidate_signal_not_classification")
        self.assertTrue(result["text_sha256"])

    def test_does_not_invent_visual_or_audio_observations(self):
        result = analyze_reference_text("A written article with a factual explanation.")
        self.assertIn("visual composition, shots and facial expression", result["unobserved_dimensions"])
        self.assertIn("music, sound effects and vocal delivery", result["unobserved_dimensions"])

    def test_requires_real_text_and_enforces_bound(self):
        with self.assertRaisesRegex(ValueError, "wajib tersedia"):
            analyze_reference_text("  ")
        with self.assertRaisesRegex(ValueError, "maksimal"):
            analyze_reference_text("x" * 80_001)

    def test_agent_prompt_defines_sarcasm_meme_satire_and_sensitivity(self):
        prompt = build_reference_analysis_prompt(
            title="Video", source_url="https://example.org/video",
            source_type="video", captured_text="Transcript: yeah right, this is great.",
        )
        self.assertIn("sarkasme", prompt)
        self.assertIn("meme", prompt)
        self.assertIn("satire", prompt)
        self.assertIn("ketimpangan kuasa", prompt)
        self.assertIn("JSON valid", prompt)
        self.assertIn("Transcript", prompt)

    def test_prompt_rejects_missing_text(self):
        with self.assertRaisesRegex(ValueError, "belum tersedia"):
            build_reference_analysis_prompt(
                title="", source_url="", source_type="video", captured_text=" ",
            )


if __name__ == "__main__":
    unittest.main()
