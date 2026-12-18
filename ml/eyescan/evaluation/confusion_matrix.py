"""Confusion-matrix figure and table helpers for EyeScan evaluation."""

from __future__ import annotations

from pathlib import Path
from typing import List, Sequence

import numpy as np

CLASS_NAMES = ["No DR", "Mild NPDR", "Moderate NPDR", "Severe NPDR", "PDR"]


def confusion_matrix_markdown(cm: Sequence[Sequence[int]], class_names: Sequence[str] = CLASS_NAMES) -> str:
    """Render a confusion matrix as a Markdown table (rows = true, columns = predicted)."""
    names = list(class_names)
    header = "| True \\ Predicted | " + " | ".join(names) + " | Total |"
    separator = "|---|" + "---|" * (len(names) + 1)
    lines = [header, separator]
    array = np.asarray(cm, dtype=int)
    for i, name in enumerate(names):
        row = array[i, : len(names)]
        lines.append(f"| {name} | " + " | ".join(str(int(v)) for v in row) + f" | {int(row.sum())} |")
    return "\n".join(lines)


def save_confusion_matrix_figure(
    cm: Sequence[Sequence[int]],
    out_path: str | Path,
    *,
    class_names: Sequence[str] = CLASS_NAMES,
    normalize: bool = False,
    title: str = "Confusion matrix",
) -> str:
    """Save the confusion matrix as a PNG figure and return the path."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    array = np.asarray(cm, dtype=float)
    if normalize:
        row_sums = array.sum(axis=1, keepdims=True)
        array = np.divide(array, row_sums, out=np.zeros_like(array), where=row_sums > 0)
        fmt = "{:.2f}"
        label = "Row-normalised proportion"
    else:
        fmt = "{:.0f}"
        label = "Count"

    names = list(class_names)
    fig, ax = plt.subplots(figsize=(7.5, 6.0), dpi=120)
    image = ax.imshow(array, interpolation="nearest", cmap="Blues")
    fig.colorbar(image, ax=ax, fraction=0.046, pad=0.04, label=label)
    ax.set_xticks(range(len(names)))
    ax.set_yticks(range(len(names)))
    ax.set_xticklabels(names, rotation=30, ha="right")
    ax.set_yticklabels(names)
    ax.set_xlabel("Predicted grade")
    ax.set_ylabel("True grade")
    ax.set_title(title)
    threshold = array.max() / 2.0 if array.size and array.max() > 0 else 0.5
    for i in range(array.shape[0]):
        for j in range(array.shape[1]):
            ax.text(
                j,
                i,
                fmt.format(array[i, j]),
                ha="center",
                va="center",
                color="white" if array[i, j] > threshold else "black",
                fontsize=9,
            )
    fig.tight_layout()
    destination = Path(out_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(destination)
    plt.close(fig)
    return str(destination)
