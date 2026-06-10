"""Context window budget enforcement (BR-006).

Provides utilities for estimating token counts and enforcing the 80%
context window budget.
"""

from __future__ import annotations


def estimate_tokens(text: str) -> int:
    """Estimate token count for a string.

    Uses the approximation of ~4 characters per token for English text.
    This is a rough estimate — production systems would use tiktoken or
    the model's actual tokenizer.
    """
    return max(1, len(text) // 4)


def calculate_budget(model_window_limit: int, budget_percentage: float = 0.8) -> int:
    """Calculate the maximum allowed tokens for prompts.

    BR-006: Total prompt size must not exceed 80% of model context window.
    """
    return int(model_window_limit * budget_percentage)


def fits_within_budget(
    content_tokens: int,
    model_window_limit: int,
    budget_percentage: float = 0.8,
) -> bool:
    """Check if content fits within the context window budget."""
    budget = calculate_budget(model_window_limit, budget_percentage)
    return content_tokens <= budget


def truncate_by_relevance(
    content_items: list[dict],
    max_tokens: int,
    reserved_tokens: int = 0,
) -> list[dict]:
    """Truncate content items by relevance to fit within token budget.

    BR-006: Truncate from lowest-relevance sources first.

    Args:
        content_items: List of {source_url, content, relevance_score} dicts.
        max_tokens: Maximum total tokens allowed.
        reserved_tokens: Tokens reserved for system prompt + other context.

    Returns:
        Truncated list of content items fitting within budget.
    """
    available_tokens = max_tokens - reserved_tokens
    if available_tokens <= 0:
        return []

    # Sort by relevance (highest first)
    sorted_items = sorted(
        content_items, key=lambda x: x.get("relevance_score", 0.0), reverse=True
    )

    result = []
    tokens_used = 0

    for item in sorted_items:
        item_tokens = estimate_tokens(item.get("content", ""))
        if tokens_used + item_tokens <= available_tokens:
            result.append(item)
            tokens_used += item_tokens
        else:
            # Try to include a truncated version of high-relevance items
            remaining = available_tokens - tokens_used
            if remaining > 100:  # Only include if meaningful amount of content
                truncated_content = item.get("content", "")[:remaining * 4]
                truncated_item = {**item, "content": truncated_content}
                result.append(truncated_item)
            break

    return result
