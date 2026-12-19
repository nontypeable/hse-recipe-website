from collections.abc import Mapping

from rapidfuzz import fuzz

MIN_SCORE = 80.0
MIN_MARGIN = 5.0


def match_product_id(
    query: str,
    names: Mapping[str, set[str]],
) -> str | None:
    if not query:
        return None

    exact = names.get(query)

    if exact is not None:
        return next(iter(exact)) if len(exact) == 1 else None

    scores: dict[str, float] = {}

    for name, product_ids in names.items():
        score = fuzz.token_sort_ratio(query, name)

        for product_id in product_ids:
            scores[product_id] = max(
                scores.get(product_id, 0.0),
                score,
            )

    ranked = sorted(
        scores.items(),
        key=lambda item: item[1],
        reverse=True,
    )

    if not ranked:
        return None

    best_id, best_score = ranked[0]

    if best_score < MIN_SCORE:
        return None

    if len(ranked) > 1 and best_score - ranked[1][1] < MIN_MARGIN:
        return None

    return best_id
