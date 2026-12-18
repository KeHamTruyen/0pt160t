from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from google.genai import types

from optibot_clone.chunking import chunk_config
from optibot_clone.gemini_store import GeminiKnowledgeStore


class StoreTests(TestCase):
    def setUp(self):
        with patch("optibot_clone.gemini_store.genai.Client"):
            self.store = GeminiKnowledgeStore("dummy", "embedding", "fileSearchStores/test")
        self.api = self.store.client.file_search_stores
        self.upload = self.api.upload_to_file_search_store
        self.upload.return_value.done = True
        self.upload.return_value.error = None
        self.upload.return_value.response = types.UploadToFileSearchStoreResponse(
            document_name="fileSearchStores/test/documents/new"
        )

    def test_active_import(self):
        self.api.documents.get.return_value = types.Document(state="STATE_ACTIVE")
        result = self.store.upload_to_file_search_store(Path("sample.md"), chunk_config(300, 40))
        self.assertEqual(result["document"], "fileSearchStores/test/documents/new")
        config = types.UploadToFileSearchStoreConfig(**self.upload.call_args.kwargs["config"])
        self.assertEqual(config.chunking_config.white_space_config.max_overlap_tokens, 40)

    def test_failed_import(self):
        self.api.documents.get.return_value = types.Document(state="STATE_FAILED")
        with self.assertRaises(RuntimeError):
            self.store.upload_to_file_search_store(Path("sample.md"), chunk_config(300, 40))

    def test_foreign_store(self):
        with self.assertRaises(ValueError):
            self.store.delete_document("fileSearchStores/other/documents/old")
        self.api.documents.delete.assert_not_called()
