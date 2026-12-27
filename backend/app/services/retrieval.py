from __future__ import annotations


def reciprocal_rank_fusion(
    rankings: dict[str, list[str]],
    *,
    k: int = 60,
) -> list[tuple[str, float, list[str]]]:
    """Fuse independent ranked result lists without mixing their raw score scales."""
    if k < 1:
        raise ValueError("RRF k must be a positive integer")
    scores: dict[str, float] = {}
    methods: dict[str, list[str]] = {}
    for method, identifiers in rankings.items():
        seen: set[str] = set()
        for position, identifier in enumerate(identifiers, start=1):
            if identifier in seen:
                continue
            seen.add(identifier)
            scores[identifier] = scores.get(identifier, 0.0) + 1.0 / (k + position)
            methods.setdefault(identifier, []).append(method)
    return [
        (identifier, score, methods[identifier])
        for identifier, score in sorted(scores.items(), key=lambda item: (-item[1], item[0]))
    ]
