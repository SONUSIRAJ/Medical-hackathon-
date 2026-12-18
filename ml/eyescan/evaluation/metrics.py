"""Classification metrics for EyeScan (five-class DR grading).

All functions take integer grade labels 0-4 (ICDR scale). ``referable DR`` is
operationalised here as grade >= 2 (moderate NPDR or worse) and reported only
as an additional descriptive block; it is not a regulated endpoint.
"""

from __future__ import annotations

from typing import Dict, List, Optional, Sequence

import numpy as np

CLASS_NAMES = ["No DR", "Mild NPDR", "Moderate NPDR", "Severe NPDR", "PDR"]
NUM_CLASSES = 5


def confusion_matrix(y_true: Sequence[int], y_pred: Sequence[int], num_classes: int = NUM_CLASSES) -> np.ndarray:
    """Rows = true label, columns = predicted label."""
    cm = np.zeros((num_classes, num_classes), dtype=np.int64)
    for t, p in zip(y_true, y_pred):
        t_i, p_i = int(t), int(p)
        if 0 <= t_i < num_classes and 0 <= p_i < num_classes:
            cm[t_i, p_i] += 1
    return cm


def _safe_div(numerator: float, denominator: float, default: float = 0.0) -> float:
    return float(numerator) / float(denominator) if denominator else default


def quadratic_weighted_kappa(
    y_true: Sequence[int], y_pred: Sequence[int], num_classes: int = NUM_CLASSES
) -> float:
    """Quadratic weighted kappa on integer grades (1.0 = perfect agreement)."""
    cm = confusion_matrix(y_true, y_pred, num_classes).astype(np.float64)
    n = cm.sum()
    if n == 0:
        return 0.0
    rows = cm.sum(axis=1)
    cols = cm.sum(axis=0)
    expected = np.outer(rows, cols) / n
    index = np.arange(num_classes)
    weights = (index[:, None] - index[None, :]) ** 2 / float(max(1, num_classes - 1) ** 2)
    observed_disagreement = float((weights * cm).sum())
    expected_disagreement = float((weights * expected).sum())
    if expected_disagreement == 0:
        return 1.0 if observed_disagreement == 0 else 0.0
    return 1.0 - observed_disagreement / expected_disagreement


def compute_classification_metrics(
    y_true: Sequence[int],
    y_pred: Sequence[int],
    y_prob: Optional[Sequence[Sequence[float]]] = None,
    num_classes: int = NUM_CLASSES,
    class_names: Optional[List[str]] = None,
) -> Dict[str, object]:
    """Return overall, per-class, confusion-matrix and optional AUROC metrics."""
    names = class_names or CLASS_NAMES
    y_t = np.asarray(y_true, dtype=int).reshape(-1)
    y_p = np.asarray(y_pred, dtype=int).reshape(-1)
    if y_t.shape != y_p.shape:
        raise ValueError("y_true and y_pred must have the same length")
    total = int(y_t.size)
    cm = confusion_matrix(y_t, y_p, num_classes)

    per_class = []
    supports = cm.sum(axis=1)
    predicted = cm.sum(axis=0)
    for c in range(num_classes):
        tp = float(cm[c, c])
        fn = float(supports[c] - cm[c, c])
        fp = float(predicted[c] - cm[c, c])
        tn = float(total - tp - fn - fp)
        precision = _safe_div(tp, tp + fp)
        recall = _safe_div(tp, tp + fn)
        f1 = _safe_div(2 * precision * recall, precision + recall)
        specificity = _safe_div(tn, tn + fp)
        per_class.append(
            {
                "class_index": c,
                "class_name": names[c] if c < len(names) else f"Class {c}",
                "support": int(supports[c]),
                "predicted": int(predicted[c]),
                "precision": precision,
                "recall_sensitivity": recall,
                "f1": f1,
                "specificity": specificity,
            }
        )

    macro_precision = float(np.mean([c["precision"] for c in per_class]))
    macro_recall = float(np.mean([c["recall_sensitivity"] for c in per_class]))
    macro_f1 = float(np.mean([c["f1"] for c in per_class]))
    weighted_f1 = _safe_div(sum(c["f1"] * c["support"] for c in per_class), total)

    # Referable DR (grade >= 2) — descriptive only.
    t_ref = y_t >= 2
    p_ref = y_p >= 2
    tp = int(np.sum(t_ref & p_ref))
    fn = int(np.sum(t_ref & ~p_ref))
    tn = int(np.sum(~t_ref & ~p_ref))
    fp = int(np.sum(~t_ref & p_ref))
    referable = {
        "positive_definition": "grade >= 2 (moderate NPDR or worse)",
        "sensitivity": _safe_div(tp, tp + fn),
        "specificity": _safe_div(tn, tn + fp),
        "ppv": _safe_div(tp, tp + fp),
        "npv": _safe_div(tn, tn + fn),
        "tp": tp,
        "fn": fn,
        "tn": tn,
        "fp": fp,
    }

    result: Dict[str, object] = {
        "n": total,
        "num_classes": num_classes,
        "class_names": names[:num_classes],
        "accuracy": _safe_div(int(np.sum(y_t == y_p)), total),
        "macro_precision": macro_precision,
        "macro_recall": macro_recall,
        "macro_f1": macro_f1,
        "weighted_f1": weighted_f1,
        "quadratic_weighted_kappa": quadratic_weighted_kappa(y_t, y_p, num_classes),
        "per_class": per_class,
        "confusion_matrix": cm.astype(int).tolist(),
        "referable_dr": referable,
    }

    if y_prob is not None:
        probs = np.asarray(y_prob, dtype=float)
        if probs.ndim != 2 or probs.shape[0] != total or probs.shape[1] != num_classes:
            raise ValueError("y_prob must have shape (n, num_classes)")
        present = set(np.unique(y_t).tolist())
        if present.issubset({c for c in range(num_classes)}) and len(present) == num_classes:
            try:
                from sklearn.metrics import roc_auc_score

                result["macro_auroc_ovr"] = float(roc_auc_score(y_t, probs, multi_class="ovr", average="macro"))
                per_class_auc = {}
                for c in range(num_classes):
                    binary = (y_t == c).astype(int)
                    if binary.sum() == 0 or binary.sum() == binary.size:
                        per_class_auc[str(c)] = None
                    else:
                        per_class_auc[str(c)] = float(roc_auc_score(binary, probs[:, c]))
                result["per_class_auroc_ovr"] = per_class_auc
            except Exception:  # noqa: BLE001 - AUROC is optional (undefined if a class is missing)
                result["macro_auroc_ovr"] = None
        else:
            result["macro_auroc_ovr"] = None
            result["auroc_note"] = "all classes must be present in y_true to compute AUROC"
    return result


def _point_metrics(y_t: np.ndarray, y_p: np.ndarray) -> Dict[str, float]:
    t_ref = y_t >= 2
    p_ref = y_p >= 2
    tp = float(np.sum(t_ref & p_ref))
    fn = float(np.sum(t_ref & ~p_ref))
    tn = float(np.sum(~t_ref & ~p_ref))
    fp = float(np.sum(~t_ref & p_ref))
    per_class_f1 = []
    for c in range(NUM_CLASSES):
        tp_c = float(np.sum((y_t == c) & (y_p == c)))
        fp_c = float(np.sum((y_t != c) & (y_p == c)))
        fn_c = float(np.sum((y_t == c) & (y_p != c)))
        prec = _safe_div(tp_c, tp_c + fp_c)
        rec = _safe_div(tp_c, tp_c + fn_c)
        per_class_f1.append(_safe_div(2 * prec * rec, prec + rec))
    return {
        "accuracy": _safe_div(int(np.sum(y_t == y_p)), y_t.size),
        "macro_f1": float(np.mean(per_class_f1)),
        "quadratic_weighted_kappa": quadratic_weighted_kappa(y_t, y_p, NUM_CLASSES),
        "referable_sensitivity": _safe_div(tp, tp + fn),
        "referable_specificity": _safe_div(tn, tn + fp),
    }


def bootstrap_confidence_intervals(
    y_true: Sequence[int],
    y_pred: Sequence[int],
    *,
    num_samples: int = 1000,
    alpha: float = 0.05,
    seed: int = 42,
) -> Dict[str, Dict[str, float]]:
    """Non-parametric bootstrap percentile CIs for the headline metrics."""
    y_t = np.asarray(y_true, dtype=int).reshape(-1)
    y_p = np.asarray(y_pred, dtype=int).reshape(-1)
    if y_t.size == 0 or y_t.size != y_p.size:
        raise ValueError("y_true and y_pred must be non-empty and the same length")
    point = _point_metrics(y_t, y_p)
    rng = np.random.default_rng(seed)
    samples = {k: [] for k in point}
    n = y_t.size
    for _ in range(int(num_samples)):
        idx = rng.integers(0, n, size=n)
        vals = _point_metrics(y_t[idx], y_p[idx])
        for k in samples:
            samples[k].append(vals[k])
    out: Dict[str, Dict[str, float]] = {}
    lo, hi = 100.0 * (alpha / 2.0), 100.0 * (1.0 - alpha / 2.0)
    for k, values in samples.items():
        arr = np.asarray(values, dtype=float)
        out[k] = {
            "point": float(point[k]),
            "lower": float(np.percentile(arr, lo)),
            "upper": float(np.percentile(arr, hi)),
            "bootstrap_mean": float(arr.mean()),
            "num_samples": int(num_samples),
            "alpha": float(alpha),
            "seed": int(seed),
        }
    return out
