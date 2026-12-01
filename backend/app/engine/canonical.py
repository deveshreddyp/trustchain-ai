from __future__ import annotations

import json
import math
from typing import Any

try:
    import rfc8785 as _rfc8785
    _HAS_RFC8785 = True
except ImportError:
    _rfc8785 = None
    _HAS_RFC8785 = False


def round_floats(obj: Any, ndigits: int = 6) -> Any:
    """Recursively round all floats to fixed precision (6 dp) for stable canonicalization."""
    if isinstance(obj, bool):
        return obj
    if isinstance(obj, float):
        if math.isnan(obj) or math.isinf(obj):
            raise ValueError(f"Non-finite float not allowed in canonical JSON: {obj}")
        r = round(obj, ndigits)
        # Avoid -0.0
        return 0.0 if r == 0.0 else r
    if isinstance(obj, dict):
        return {str(k): round_floats(v, ndigits) for k, v in obj.items()}
    if isinstance(obj, list):
        return [round_floats(v, ndigits) for v in obj]
    if isinstance(obj, tuple):
        return [round_floats(v, ndigits) for v in obj]
    return obj


def _jcs_serialize(obj: Any) -> str:
    """Pure-Python RFC 8785 (JCS) serializer fallback when rfc8785 package is absent."""
    if obj is None:
        return "null"
    if isinstance(obj, bool):
        return "true" if obj else "false"
    if isinstance(obj, int):
        return str(obj)
    if isinstance(obj, float):
        if obj == 0.0:
            return "0"
        if obj.is_integer() and abs(obj) < 1e15:
            return str(int(obj))
        return repr(obj)
    if isinstance(obj, str):
        return json.dumps(obj, ensure_ascii=False)
    if isinstance(obj, list):
        return "[" + ",".join(_jcs_serialize(item) for item in obj) + "]"
    if isinstance(obj, dict):
        # RFC 8785 orders keys by UTF-16 code units
        sorted_keys = sorted(obj.keys(), key=lambda s: s.encode("utf-16-be"))
        items = [
            f"{json.dumps(k, ensure_ascii=False)}:{_jcs_serialize(obj[k])}"
            for k in sorted_keys
        ]
        return "{" + ",".join(items) + "}"
    return json.dumps(obj, ensure_ascii=False)


def canonical_bytes(obj: Any) -> bytes:
    """Return RFC 8785 canonical JSON UTF-8 bytes after rounding all floats to 6 dp."""
    cleaned = round_floats(obj, ndigits=6)
    if _HAS_RFC8785 and _rfc8785 is not None:
        return _rfc8785.dumps(cleaned)
    return _jcs_serialize(cleaned).encode("utf-8")


def canonical_str(obj: Any) -> str:
    return canonical_bytes(obj).decode("utf-8")
