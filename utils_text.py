import re
from typing import List
def simple_token_count(text: str) -> int:
    return max(1, len(text.split()))
def sliding_chunks(text: str, target_tokens: int = 200, stride: int = 70) -> List[str]:
    words = text.split(); out=[]; i=0
    while i < len(words):
        chunk = words[i:i+target_tokens]
        if not chunk: break
        out.append(" ".join(chunk))
        i += stride
        if i >= len(words) and len(chunk) < target_tokens: break
    if out and out[-1] != " ".join(words[-target_tokens:]):
        out.append(" ".join(words[-target_tokens:]))
    return out
def normalize_text(text: str) -> str:
    text = text.strip()
    text = re.sub(r'\s+', ' ', text)
    return text
