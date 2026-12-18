def chunk_config(size: int, overlap: int) -> dict:
    if not 0 <= overlap < size:
        raise ValueError("Expected 0 <= CHUNK_OVERLAP < CHUNK_SIZE")
    return {"white_space_config": {
        "max_tokens_per_chunk": size,
        "max_overlap_tokens": overlap,
    }}


def estimated_chunks(text: str, size: int, overlap: int) -> int:
    words = len(text.split())
    if words <= size:
        return int(bool(words))
    stride = size - overlap
    return 1 + (words - size + stride - 1) // stride
