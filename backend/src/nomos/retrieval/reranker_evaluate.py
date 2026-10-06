"""Exploratory threshold selection; never treat relevance as validated support."""

import math


def choose_threshold(rows: list[tuple[bool, float | None]]) -> float:
    if not any(expected for expected, _ in rows) or not any(not expected for expected, _ in rows):
        raise ValueError("Calibration requires supported and unsupported questions")
    values = {value for _, value in rows if value is not None and math.isfinite(value)}
    if not values:
        raise ValueError("No finite calibration scores")
    thresholds = values | {math.nextafter(value, math.inf) for value in values}
    def loss(threshold):
        false_passes = sum(not expected and value is not None and value >= threshold for expected, value in rows)
        false_abstentions = sum(expected and (value is None or value < threshold) for expected, value in rows)
        return false_passes, false_abstentions, threshold
    return min(thresholds, key=loss)


def topical_threshold(out_of_domain_scores: list[float | None]) -> float:
    """Most permissive cut that still blocks every out-of-domain calibration question.

    Questions near the corpus pass on to generation, whose empty answer is the second gate."""
    values = [value for value in out_of_domain_scores if value is not None and math.isfinite(value)]
    if not values:
        raise ValueError("Calibration requires scored out-of-domain questions")
    return math.nextafter(max(values), math.inf)
