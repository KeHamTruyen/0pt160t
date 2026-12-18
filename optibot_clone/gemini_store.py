from pathlib import Path
import time
from typing import Any

from google import genai
from google.genai.errors import ClientError


class GeminiKnowledgeStore:
    """Manages a Gemini File Search Store for support docs."""

    def __init__(
        self,
        api_key: str,
        embedding_model: str,
        store_name: str = "",
        store_display_name: str = "optibot-support-docs",
    ) -> None:
        self.client = genai.Client(api_key=api_key)
        self.embedding_model = embedding_model
        self.store_name = store_name
        self.store_display_name = store_display_name

    def ensure_store(self) -> str:
        if self.store_name:
            return self.store_name

        store = self.client.file_search_stores.create(
            config={
                "display_name": self.store_display_name,
                "embedding_model": self.embedding_model,
            }
        )
        self.store_name = store.name
        return self.store_name

    def check_store(self, explicit: bool) -> None:
        if self.store_name:
            try:
                self.client.file_search_stores.get(name=self.store_name)
            except ClientError as exc:
                if explicit or exc.code not in (403, 404):
                    raise
                self.store_name = ""
        self.ensure_store()

    def delete_document(self, name: str) -> None:
        if not name.startswith(f"{self.store_name}/documents/"):
            raise ValueError("Document belongs to another store")
        try:
            self.client.file_search_stores.documents.delete(name=name, config={"force": True})
        except ClientError as exc:
            if exc.code != 404:
                raise

    def upload_to_file_search_store(self, path: Path, config: dict) -> dict[str, Any]:
        store_name = self.ensure_store()
        operation = self.client.file_search_stores.upload_to_file_search_store(
            file_search_store_name=store_name,
            file=str(path),
            config={"display_name": path.name, "mime_type": "text/markdown",
                    "chunking_config": config},
        )

        deadline = time.monotonic() + 300
        while not operation.done:
            if time.monotonic() >= deadline:
                raise TimeoutError(f"Import timed out: {path}")
            time.sleep(5)
            operation = self.client.operations.get(operation)

        if getattr(operation, "error", None):
            raise RuntimeError(f"File Search import failed for {path}: {operation.error}")

        response = getattr(operation, "response", None)
        name = getattr(response, "document_name", None)
        if name and "/" not in name:
            name = f"{store_name}/documents/{name}"
        if not name or not name.startswith(f"{store_name}/documents/"):
            raise RuntimeError(f"Missing or unexpected document ID for {path}")
        while True:
            document = self.client.file_search_stores.documents.get(name=name)
            if document.state == "STATE_ACTIVE":
                break
            if document.state != "STATE_PENDING" or time.monotonic() >= deadline:
                raise RuntimeError(f"Document not active: {name} ({document.state})")
            time.sleep(3)
        return {
            "file_search_store_name": store_name,
            "operation_name": getattr(operation, "name", None),
            "document": name,
            "display_name": path.name,
        }
