"""Calibration diagnostics and temperature scaling for EyeScan."""

from __future__ import annotations

from typing import Dict, List, Sequence

import numpy as np

NUM_CLASSES = 5


def _softmax(logits: np.ndarray) -> np.ndarray:
    shifted = logits - logits.max(axis=1, keepdims=True)
    exp = np.exp(shifted)
    return exp / exp.sum(axis=1, keepdims=True)


def _nll(logits: np.ndarray, y_true: np.ndarray) -> float:
    probs = _softmax(logits)
    true_probs = np.clip(probs[np.arange(y_true.size), y_true], 1e-12, 1.0)
    return float(-np.mean(np.log(true_probs)))


def expected_calibration_error(
    y_true: Sequence[int], y_prob: Sequence[Sequence[float]], n_bins: int = 10
) -> float:
    """Top-label expected calibration error (ECE)."""
    y_t = np.asarray(y_true, dtype=int).reshape(-1)
    probs = np.asarray(y_prob, dtype=float)
    confidence = probs.max(axis=1)
    predicted = probs.argmax(axis=1)
    correct = (predicted == y_t).astype(float)
    bins = np.linspace(0.0, 1.0, n_bins + 1)
    ece = 0.0
    for i in range(n_bins):
        lower, upper = bins[i], bins[i + 1]
        if i == n_bins - 1:
            selector = (confidence >= lower) & (confidence <= upper)
        else:
            selector = (confidence >= lower) & (confidence < upper)
        count = int(selector.sum())
        if count:
            ece += (count / y_t.size) * abs(float(correct[selector].mean()) - float(confidence[selector].mean()))
    return float(ece)


def brier_score(y_true: Sequence[int], y_prob: Sequence[Sequence[float]]) -> float:
    """Multi-class Brier score (mean squared error against the one-hot label)."""
    y_t = np.asarray(y_true, dtype=int).reshape(-1)
    probs = np.asarray(y_prob, dtype=float)
    one_hot = np.zeros_like(probs)
    one_hot[np.arange(y_t.size), y_t] = 1.0
    return float(np.mean(np.sum((probs - one_hot) ** 2, axis=1)))


def reliability_curve(
    y_true: Sequence[int], y_prob: Sequence[Sequence[float]], n_bins: int = 10
) -> List[Dict[str, float]]:
    y_t = np.asarray(y_true, dtype=int).reshape(-1)
    probs = np.asarray(y_prob, dtype=float)
    confidence = probs.max(axis=1)
    correct = (probs.argmax(axis=1) == y_t).astype(float)
    bins = np.linspace(0.0, 1.0, n_bins + 1)
    curve: List[Dict[str, float]] = []
    for i in range(n_bins):
        lower, upper = float(bins[i]), float(bins[i + 1])
        if i == n_bins - 1:
            selector = (confidence >= lower) & (confidence <= upper)
        else:
            selector = (confidence >= lower) & (confidence < upper)
        count = int(selector.sum())
        curve.append(
            {
                "bin_lower": lower,
                "bin_upper": upper,
                "count": count,
                "mean_confidence": float(confidence[selector].mean()) if count else 0.0,
                "accuracy": float(correct[selector].mean()) if count else 0.0,
            }
        )
    return curve


def apply_temperature(logits: Sequence[Sequence[float]], temperature: float) -> np.ndarray:
    if temperature <= 0:
        raise ValueError("temperature must be positive")
    return _softmax(np.asarray(logits, dtype=float) / float(temperature))


def fit_temperature(logits: Sequence[Sequence[float]], y_true: Sequence[int]) -> float:
    """Fit a single scalar temperature T > 0 minimising NLL (ternary search on log T)."""
    z = np.asarray(logits, dtype=float)
    y = np.asarray(y_true, dtype=int).reshape(-1)
    if z.ndim != 2 or z.shape[0] != y.size:
        raise ValueError("logits and y_true must align")

    def loss(log_t: float) -> float:
        return _nll(z / float(np.exp(log_t)), y)

    low, high = float(np.log(0.05)), float(np.log(20.0))
    for _ in range(60):
        m1 = low + (high - low) / 3.0
        m2 = high - (high - low) / 3.0
        if loss(m1) < loss(m2):
            high = m2
        else:
            low = m1
    return float(np.exp((low + high) / 2.0))


def calibration_summary(
    y_true: Sequence[int], y_prob: Sequence[Sequence[float]], n_bins: int = 10
) -> Dict[str, object]:
    return {
        "expected_calibration_error": expected_calibration_error(y_true, y_prob, n_bins=n_bins),
        "brier_score": brier_score(y_true, y_prob),
        "n_bins": int(n_bins),
        "reliability_curve": reliability_curve(y_true, y_prob, n_bins=n_bins),
    }
