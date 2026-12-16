"""Token estimation for routing."""

from __future__ import annotations

from local_slm_router.models import ChatMessage


def message_text_content(content: str | list | None) -> str:
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    parts: list[str] = []
    for block in content:
        if isinstance(block, dict) and (
            (block.get("type") == "text" and "text" in block) or "text" in block
        ):
            parts.append(str(block["text"]))
    return "\n".join(parts)


def flatten_messages(messages: list[ChatMessage]) -> str:
    chunks: list[str] = []
    for m in messages:
        chunks.append(f"{m.role}: {message_text_content(m.content)}")
    return "\n\n".join(chunks)


def estimate_tokens(text: str) -> int:
    try:
        import tiktoken

        enc = tiktoken.get_encoding("cl100k_base")
        return len(enc.encode(text))
    except Exception:
        return max(1, len(text) // 4)