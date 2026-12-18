from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from optibot_clone.chunking import chunk_config, estimated_chunks
from optibot_clone.config import Settings
from optibot_clone.pipeline import run_pipeline
from optibot_clone.scraper import Article, article_to_markdown, content_hash
from optibot_clone.state import read_json

ARTICLE = Article(1, "Example", "1-example", "https://support.optisigns.com/hc/1",
                  '<nav>menu</nav><div class="ad">advert</div><h2>How</h2>'
                  '<a href="../guide">Guide</a><pre>if x:\n    run()</pre>', "today")


class IngestionTests(TestCase):
    def test_clean_html(self):
        md = article_to_markdown(ARTICLE)
        for expected in ("## How", "[Guide](../guide)", "```", "    run()"):
            self.assertIn(expected, md)
        self.assertNotIn("menu", md)
        self.assertNotIn("advert", md)

    def test_hash(self):
        self.assertEqual(content_hash("abc"), "ba7816bf8f01cfea414140de5dae2223"
                         "b00361a396177a9cb410ff61f20015ad")

    def test_overlap(self):
        self.assertEqual(estimated_chunks("word " * 560, 300, 40), 2)
        self.assertEqual(estimated_chunks("word " * 561, 300, 40), 3)
        with self.assertRaises(ValueError):
            chunk_config(10, 10)

    @patch("optibot_clone.pipeline.fetch_articles")
    @patch("optibot_clone.pipeline.GeminiKnowledgeStore")
    def test_delta_and_recovery(self, factory, fetch):
        with TemporaryDirectory() as folder:
            settings = Settings("dummy", required_article_ids=(), docs_dir=folder,
                                state_path=str(Path(folder) / "state.json"),
                                upload_log_path=str(Path(folder) / "log.json"))
            store = factory.return_value
            store.store_name = "fileSearchStores/test"
            upload = store.upload_to_file_search_store
            upload.return_value = {"file_search_store_name": store.store_name, "document": "v1"}
            fetch.return_value = [ARTICLE]
            self.assertEqual(run_pipeline(settings)["added"], 1)
            self.assertEqual(run_pipeline(settings)["skipped"], 1)
            upload.assert_called_once()
            self.assertEqual(upload.call_args.args[1], chunk_config(300, 40))
            fetch.return_value = [replace(ARTICLE, html="Updated")]
            upload.side_effect = TimeoutError()
            with self.assertRaises(TimeoutError):
                run_pipeline(settings)
            store.delete_document.assert_not_called()
            upload.side_effect = None
            upload.return_value = dict(upload.return_value, document="v2")
            store.delete_document.side_effect = TimeoutError()
            with self.assertRaises(TimeoutError):
                run_pipeline(settings)
            self.assertEqual(read_json(settings.state_path)["articles"]["1"]["document"], "v2")
            store.delete_document.side_effect = None
            self.assertEqual(run_pipeline(settings)["skipped"], 1)
            store.delete_document.assert_called_with("v1")
            self.assertEqual(upload.call_count, 3)
            fetch.return_value = [replace(ARTICLE, html="Another update")]
            upload.return_value = dict(upload.return_value, document="v3")
            self.assertEqual(run_pipeline(settings)["updated"], 1)
