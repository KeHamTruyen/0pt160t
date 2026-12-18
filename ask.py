import re
import sys

from optibot_clone.config import Settings
from optibot_clone.state import read_json


SYSTEM_PROMPT = """You are OptiBot, the customer-support bot for OptiSigns.com.
• Tone: helpful, factual, concise.
• Only answer using the uploaded docs.
• Max 5 bullet points; else link to the doc.
• Cite up to 3 "Article URL:" lines per reply."""


REFUSAL = "I couldn't find this information in the uploaded OptiSigns documentation."


def grounded_answer(question, response, records):
    if not response.candidates:
        return REFUSAL
    candidate = response.candidates[0]
    metadata = candidate.grounding_metadata
    if not metadata or not candidate.content:
        return REFUSAL

    by_title = {row["slug"] + ".md": row for row in records.values() if row.get("document")}
    chunks = metadata.grounding_chunks or []
    supported = []
    for support in metadata.grounding_supports or []:
        if not support.segment or not support.segment.text:
            continue
        for index in support.grounding_chunk_indices or []:
            if not 0 <= index < len(chunks):
                continue
            ctx = chunks[index].retrieved_context
            if not ctx or not ctx.text:
                continue
            row = by_title.get(ctx.title)
            if not row or not row["url"].startswith("https://support.optisigns.com/hc/"):
                continue
            if ctx.document_name and ctx.document_name != row["document"]:
                continue
            supported.append((support.segment.text, ctx.text, row["url"]))

    bullets, urls, evidence = [], [], []
    for line in (response.text or "").splitlines():
        line = line.strip()
        if not line or "article url:" in line.lower():
            continue
        if re.search(r"https?://|www\.|\]\(", line, re.I):
            return REFUSAL
        body = re.sub(r"^(?:[-*•]|\d+[.)])\s+", "", line)
        matched = [(text, url) for segment, text, url in supported
                   if body.rstrip(".") in segment]
        if body == "NO_ANSWER" or not body.strip(".") or not matched or len(bullets) >= 5:
            return REFUSAL
        bullets.append("- " + body)
        for text, url in matched:
            evidence.append(text)
            if url not in urls:
                urls.append(url)

    # A related troubleshooting article alone cannot justify a missing quoted term.
    terms = re.findall(r'"([^"]+)"', question)
    context = " ".join(evidence).casefold()
    if not bullets or len(urls) > 3 or any(t.casefold() not in context for t in terms):
        return REFUSAL
    return "\n".join(bullets + [f"Article URL: {url}" for url in urls])


def main() -> None:
    from google import genai

    settings = Settings.from_env()
    state = read_json(settings.state_path)
    store = state.get("file_search_store_name")
    if not store or state.get("version") != 2 or settings.file_search_store_name not in ("", store):
        raise RuntimeError("Run python main.py first to index this store.")

    question = " ".join(sys.argv[1:]) or "How do I add a YouTube video?"
    with genai.Client(api_key=settings.gemini_api_key) as client:
        response = client.models.generate_content(
            model=settings.gemini_model,
            contents=(
                "Only give directly supported steps, one short sentence per bullet. "
                "No introduction, links or citations; the application adds citations. "
                "If the exact task isn't documented, return NO_ANSWER only. "
                "Do not suggest alternatives.\nQuestion: " + question
            ),
            config={
                "system_instruction": SYSTEM_PROMPT,
                "tools": [{"file_search": {"file_search_store_names": [store]}}],
            },
        )
    print(grounded_answer(question, response, state["articles"]))


if __name__ == "__main__":
    main()
