from unittest import TestCase
from google.genai.types import GenerateContentResponse

from ask import REFUSAL, grounded_answer

URL = "https://support.optisigns.com/hc/en-us/articles/1"
ROWS = {"1": {"slug": "1-video", "url": URL, "document": "doc1"}}


def answer(question="Add YouTube?", title="1-video.md", extra="", indices=(0,)):
    text = "Open the YouTube app."
    response = GenerateContentResponse(candidates=[{
        "content": {"parts": [{"text": "- " + text + extra}]},
        "grounding_metadata": {
            "grounding_chunks": [{"retrieved_context": {"title": title, "text": text}}],
            "grounding_supports": [{"segment": {"text": text},
                                    "grounding_chunk_indices": list(indices)}],
        },
    }])
    return grounded_answer(question, response, ROWS)


class AnswerTests(TestCase):
    def test_authoritative_url(self):
        result = answer(extra="\nArticle URL: https://invented.example")
        self.assertEqual(result, "- Open the YouTube app.\nArticle URL: " + URL)

    def test_unknown_source(self):
        self.assertEqual(answer(title="old.md"), REFUSAL)

    def test_unsupported_claim(self):
        self.assertEqual(answer(extra="\n- Reset the player."), REFUSAL)

    def test_missing_evidence(self):
        self.assertEqual(answer(indices=()), REFUSAL)
        self.assertEqual(answer(indices=(9,)), REFUSAL)

    def test_missing_quoted_term(self):
        self.assertEqual(answer('How do I "unpin" the app?'), REFUSAL)
