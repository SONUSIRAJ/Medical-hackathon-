"""Loss functions and class-weight utilities for EyeScan training."""

from __future__ import annotations

from typing import Optional, Sequence

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F


def compute_class_weights(labels: Sequence[int], num_classes: int = 5) -> torch.Tensor:
    """Inverse-frequency class weights: total / (num_classes * count_c).

    Classes absent from the training labels are given a count of 1 so the
    weights stay finite; they are not silently dropped.
    """
    array = np.asarray(labels, dtype=int).reshape(-1)
    counts = np.bincount(array[array >= 0], minlength=num_classes).astype(np.float64)[:num_classes]
    effective = np.maximum(counts, 1.0)
    weights = effective.sum() / (float(num_classes) * effective)
    return torch.tensor(weights, dtype=torch.float32)


class FocalLoss(nn.Module):
    """Multi-class focal loss on logits: -alpha*(1-p_t)^gamma * log(p_t)."""

    def __init__(self, gamma: float = 2.0, weight: Optional[torch.Tensor] = None, reduction: str = "mean"):
        super().__init__()
        self.gamma = float(gamma)
        self.weight = weight
        self.reduction = reduction

    def forward(self, logits: torch.Tensor, targets: torch.Tensor) -> torch.Tensor:
        log_probs = F.log_softmax(logits, dim=-1)
        log_pt = log_probs.gather(1, targets.view(-1, 1)).squeeze(1)
        pt = log_pt.exp()
        loss = (1.0 - pt).pow(self.gamma) * (-log_pt)
        if self.weight is not None:
            loss = loss * self.weight.to(loss.device)[targets]
        if self.reduction == "mean":
            return loss.mean()
        if self.reduction == "sum":
            return loss.sum()
        return loss


def build_loss(
    name: str = "weighted_ce",
    class_weights: Optional[torch.Tensor] = None,
    *,
    gamma: float = 2.0,
    label_smoothing: float = 0.0,
):
    """Return a callable criterion(logits, targets)."""
    if name == "ce":
        return nn.CrossEntropyLoss(label_smoothing=float(label_smoothing))
    if name == "weighted_ce":
        return nn.CrossEntropyLoss(weight=class_weights, label_smoothing=float(label_smoothing))
    if name == "focal":
        return FocalLoss(gamma=gamma, weight=class_weights)
    raise ValueError(f"Unsupported loss '{name}'. Use one of: ce, weighted_ce, focal")
