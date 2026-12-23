import re
import uuid


def build_unique_slug(text: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:80]
    if not base:
        base = "profile"
    suffix = uuid.uuid4().hex[:8]
    return f"{base}-{suffix}"
