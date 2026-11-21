"""Offline, reproducible forecast benchmark for the BrownIn demo.

The model is deliberately small and dependency-free: a squared-error gradient
boosting regressor made of decision stumps.  It is useful here because its
behaviour and the synthetic data generating process can be inspected in one
file; it is not presented as a production feeder forecast.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable
import math

def _mean(values: list[float]) -> float:
    return sum(values) / len(values)


def _quantile(values: list[float], probability: float) -> float:
    ordered = sorted(values)
    position = (len(ordered) - 1) * probability
    lower, upper = int(position), math.ceil(position)
    if lower == upper:
        return ordered[lower]
    return ordered[lower] + (ordered[upper] - ordered[lower]) * (position - lower)


@dataclass(frozen=True)
class Benchmark:
    persistence_mae_kw: float
    gradient_boosting_mae_kw: float
    gradient_boosting_bias_kw: float
    residual_p90_kw: float
    train_rows: int
    test_rows: int

    def as_dict(self) -> dict:
        return {
            "label": "SIM",
            "method": "gradient_boosted_stumps",
            "persistence": {"mae_kw": round(self.persistence_mae_kw, 3)},
            "gradient_boosting": {
                "mae_kw": round(self.gradient_boosting_mae_kw, 3),
                "bias_kw": round(self.gradient_boosting_bias_kw, 3),
                "uncertainty_p90_kw": round(self.residual_p90_kw, 3),
            },
            "held_out": {"train_rows": self.train_rows, "test_rows": self.test_rows},
            "upgrade_wins": self.gradient_boosting_mae_kw < self.persistence_mae_kw,
        }


class GradientBoostedStumps:
    """Tiny least-squares gradient boosting regressor for numeric features."""

    def __init__(self, rounds: int = 35, learning_rate: float = 0.12):
        self.rounds, self.learning_rate = rounds, learning_rate
        self.base = 0.0
        self.stumps: list[tuple[int, float, float, float]] = []

    def fit(self, x: list[list[float]], y: list[float]) -> "GradientBoostedStumps":
        self.base = _mean(y)
        predicted = [self.base] * len(y)
        # Candidate boundaries are quantiles, avoiding an expensive/all-data search.
        for _ in range(self.rounds):
            residual = [actual - estimate for actual, estimate in zip(y, predicted)]
            best: tuple[float, int, float, float, float] | None = None
            for feature in range(len(x[0])):
                column = [row[feature] for row in x]
                thresholds = {_quantile(column, .08 + index * .84 / 17) for index in range(18)}
                for threshold in thresholds:
                    left = [value <= threshold for value in column]
                    if not any(left) or all(left):
                        continue
                    left_residual = [value for value, is_left in zip(residual, left) if is_left]
                    right_residual = [value for value, is_left in zip(residual, left) if not is_left]
                    lvalue, rvalue = _mean(left_residual), _mean(right_residual)
                    error = sum((value - lvalue) ** 2 for value in left_residual) + sum((value - rvalue) ** 2 for value in right_residual)
                    if best is None or error < best[0]:
                        best = (float(error), feature, float(threshold), float(lvalue), float(rvalue))
            if best is None:
                break
            _, feature, threshold, left_value, right_value = best
            self.stumps.append((feature, threshold, left_value, right_value))
            predicted = [estimate + self.learning_rate * (left_value if row[feature] <= threshold else right_value)
                         for estimate, row in zip(predicted, x)]
        return self

    def predict(self, x: list[list[float]]) -> list[float]:
        predicted = [self.base] * len(x)
        for feature, threshold, left_value, right_value in self.stumps:
            predicted = [estimate + self.learning_rate * (left_value if row[feature] <= threshold else right_value)
                         for estimate, row in zip(predicted, x)]
        return predicted


def synthetic_history(days: int = 90, seed: int = 2026) -> tuple[list[list[float]], list[float], list[float]]:
    """Return features, target and persistence baseline for hourly synthetic load."""
    # A local PRNG keeps the fixture deterministic without a scientific stack.
    import random
    rng = random.Random(seed)
    total = days * 24
    hours = [index % 24 for index in range(total)]
    days_index = [index // 24 for index in range(total)]
    hot_day = [31 + 4 * math.sin(2 * math.pi * day / 18) + rng.gauss(0, 1.2) for day in range(days)]
    temperature = [hot_day[day] + 1.8 * math.sin(2 * math.pi * (hour - 14) / 24) for hour, day in zip(hours, days_index)]
    evening = [math.exp(-((hour - 20) / 2.4) ** 2) for hour in hours]
    weekend = [float(day % 7 >= 5) for day in days_index]
    load = [62 + 40 * peak + 1.65 * (temp - 30) + 4 * is_weekend + rng.gauss(0, 2.2)
            for peak, temp, is_weekend in zip(evening, temperature, weekend)]
    # Forecast is made one hour ahead, using known calendar/weather and last load.
    features = [[math.sin(2 * math.pi * hours[index] / 24), math.cos(2 * math.pi * hours[index] / 24),
                 temperature[index], weekend[index], load[index - 1]] for index in range(1, total)]
    return features, load[1:], load[:-1]


def benchmark() -> Benchmark:
    x, y, persistence = synthetic_history()
    split = int(len(y) * .75)  # chronological hold-out: no future observations in training
    model = GradientBoostedStumps().fit(x[:split], y[:split])
    prediction = model.predict(x[split:])
    truth, baseline = y[split:], persistence[split:]
    residual = [estimate - actual for estimate, actual in zip(prediction, truth)]
    return Benchmark(
        persistence_mae_kw=_mean([abs(estimate - actual) for estimate, actual in zip(baseline, truth)]),
        gradient_boosting_mae_kw=_mean([abs(value) for value in residual]),
        gradient_boosting_bias_kw=_mean(residual),
        residual_p90_kw=_quantile([abs(value) for value in residual], .90),
        train_rows=split,
        test_rows=len(truth),
    )
