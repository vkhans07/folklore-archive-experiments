"""Conservative runtime guard; stopped outputs are failures, never repaired."""
import json
import re
from collections import Counter


def invalid_object_prefix(text):
    stripped = text.lstrip(" \t\r\n")
    return bool(stripped) and not stripped.startswith("{")


def repetitive_tail(tokens, minimum_span=256, max_period=512):
    if len(tokens) < minimum_span:
        return False
    for period in range(1, max_period + 1):
        repetitions = max(8, (minimum_span + period - 1) // period)
        span = period * repetitions
        if span <= len(tokens) and tokens[-span:] == tokens[-period:] * repetitions:
            return True
    return False


def repeated_annotation_objects(text):
    counts = Counter()
    for match in re.finditer(r'\{[^{}]*"bbox"\s*:\s*\[[^\]]*\][^{}]*\}', text, flags=re.DOTALL):
        try:
            value = json.loads(match.group())
        except ValueError:
            continue
        if isinstance(value, dict) and {"page_num", "label", "text", "bbox"} <= set(value):
            key = json.dumps(value, sort_keys=True, ensure_ascii=False)
            counts[key] += 1
            if counts[key] >= 3:
                return True
    return False
