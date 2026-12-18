from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from optibot_clone.chunking import chunk_config, estimated_chunks
from optibot_clone.config import Settings
from optibot_clone.gemini_store import GeminiKnowledgeStore
from optibot_clone.scraper import fetch_article_by_id, fetch_articles, iter_markdown_articles
from optibot_clone.state import read_json, write_json


def run_pipeline(settings: Settings) -> dict[str, Any]:
    docs_dir = Path(settings.docs_dir)
    docs_dir.mkdir(parents=True, exist_ok=True)

    previous = read_json(settings.state_path)
    config = chunk_config(settings.chunk_size, settings.chunk_overlap)
    # Legacy state has no document IDs and cannot safely replace old versions.
    cached = previous.get("file_search_store_name", "") if previous.get("version") == 2 else ""
    store = GeminiKnowledgeStore(
        api_key=settings.gemini_api_key,
        embedding_model=settings.gemini_file_search_embedding_model,
        store_name=settings.file_search_store_name
        or cached,
        store_display_name=settings.file_search_store_display_name,
    )

    stats: dict[str, Any] = {
        "started_at": datetime.now(timezone.utc).isoformat(),
        "added": 0,
        "updated": 0,
        "skipped": 0,
        "files_uploaded": 0,
        "chunks_estimated": 0,
        "chunking_config": config,
        "file_search_store_name": "",
        "articles": [],
    }

    articles = fetch_articles(
        settings.support_base_url,
        settings.article_locale,
        settings.max_articles,
    )
    seen_ids = {article.id for article in articles}
    for article_id in settings.required_article_ids:
        if article_id not in seen_ids:
            articles.append(fetch_article_by_id(settings.support_base_url, article_id))
            seen_ids.add(article_id)

    total = len(articles)
    print(f"Fetched {total} articles from {settings.support_base_url}", flush=True)

    if not articles:
        raise RuntimeError("No published articles returned")
    store.check_store(explicit=bool(settings.file_search_store_name))
    records = previous.get("articles", {}) if cached == store.store_name else {}
    state = {"version": 2, "file_search_store_name": store.store_name, "articles": records}

    def checkpoint():
        state["generated_at"] = datetime.now(timezone.utc).isoformat()
        write_json(settings.state_path, state)

    def cleanup(record):
        if record.get("pending_delete"):
            store.delete_document(record["pending_delete"])
            del record["pending_delete"]
            checkpoint()

    checkpoint()
    for record in records.values():
        cleanup(record)

    for index, (article, markdown, digest) in enumerate(iter_markdown_articles(articles), start=1):
        article_key = str(article.id)
        old = records.get(article_key)
        path = docs_dir / f"{article.slug}.md"

        next_article = {
            "title": article.title,
            "url": article.url,
            "slug": article.slug,
            "hash": digest,
            "updated_at": article.updated_at,
            "path": str(path),
        }
        if not path.exists() or path.read_text(encoding="utf-8") != markdown:
            path.write_text(markdown, encoding="utf-8", newline="\n")
        if (old and old.get("hash") == digest and old.get("document")
                and old.get("chunking_config") == config):
            stats["skipped"] += 1
            print(f"[{index}/{total}] skipped: {article.title}", flush=True)
            continue

        chunks = estimated_chunks(markdown, settings.chunk_size, settings.chunk_overlap)
        upload = store.upload_to_file_search_store(path, config)
        next_article.update(document=upload["document"], chunking_config=config)
        if old and old.get("document") and old["document"] != upload["document"]:
            next_article["pending_delete"] = old["document"]
        records[article_key] = next_article
        checkpoint()
        cleanup(next_article)

        if old:
            stats["updated"] += 1
            status = "updated"
        else:
            stats["added"] += 1
            status = "added"

        stats["files_uploaded"] += 1
        stats["chunks_estimated"] += chunks
        stats["articles"].append(
            {
                "id": article.id,
                "title": article.title,
                "url": article.url,
                "status": status,
                "chunks_estimated": chunks,
                "file_search": upload,
            }
        )

    stats["file_search_store_name"] = store.store_name
    stats["finished_at"] = datetime.now(timezone.utc).isoformat()
    write_json(settings.upload_log_path, stats)
    return stats
