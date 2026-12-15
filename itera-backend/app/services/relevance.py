"""Keyword-based relevance gate for progress logs."""

KEYWORD_THRESHOLD_PCT = 15.0


def relevance_passes(keyword_result: dict) -> tuple[bool, dict]:
    """Return (passes, match_details) from a fuzzy_keyword_match result."""
    pct = keyword_result.get("match_percentage", 0.0)
    details = {
        "keyword_match_percentage": pct,
        "keywords_matched": keyword_result.get("matched_keywords", []),
        "keywords_missed": keyword_result.get("unmatched_keywords", []),
    }
    if keyword_result.get("total_keywords", 0) == 0:
        # No keywords to check against (no knowledge base yet, or lookup failed):
        # skip this gate rather than rejecting every log. The specificity layer still runs.
        return True, details
    return pct >= KEYWORD_THRESHOLD_PCT, details
