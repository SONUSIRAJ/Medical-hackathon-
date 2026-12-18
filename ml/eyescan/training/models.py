"""Model builders, device selection and checkpoint helpers for EyeScan."""

from __future__ import annotations

from pathlib import Path
from typing import Dict, Optional

import torch
import torch.nn as nn

SUPPORTED_ARCHES = ("efficientnet_b0", "resnet50")


def build_model(arch: str = "efficientnet_b0", num_classes: int = 5, pretrained: bool = True) -> nn.Module:
    """Build a transfer-learning classifier with ``num_classes`` outputs."""
    from torchvision import models as tv_models

    if arch == "efficientnet_b0":
        weights = tv_models.EfficientNet_B0_Weights.IMAGENET1K_V1 if pretrained else None
        model = tv_models.efficientnet_b0(weights=weights)
        in_features = model.classifier[1].in_features
        model.classifier[1] = nn.Linear(in_features, num_classes)
    elif arch == "resnet50":
        weights = tv_models.ResNet50_Weights.IMAGENET1K_V2 if pretrained else None
        model = tv_models.resnet50(weights=weights)
        model.fc = nn.Linear(model.fc.in_features, num_classes)
    else:
        raise ValueError(f"Unsupported architecture '{arch}'. Supported: {', '.join(SUPPORTED_ARCHES)}")
    return model


def select_device(preferred: str = "auto") -> torch.device:
    """Pick a device: explicit name, or auto order cuda → mps → cpu."""
    if preferred and preferred.lower() not in ("auto", ""):
        return torch.device(preferred)
    if torch.cuda.is_available():
        return torch.device("cuda")
    mps = getattr(torch.backends, "mps", None)
    if mps is not None and mps.is_available():
        return torch.device("mps")
    return torch.device("cpu")


def count_parameters(model: nn.Module) -> int:
    return int(sum(p.numel() for p in model.parameters() if p.requires_grad))


def save_checkpoint(path: str | Path, model: nn.Module, meta: Dict[str, object]) -> str:
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    torch.save({"model_state": model.state_dict(), "meta": dict(meta)}, destination)
    return str(destination)


def load_checkpoint(path: str | Path, map_location: Optional[str] = "cpu") -> Dict[str, object]:
    payload = torch.load(str(path), map_location=map_location, weights_only=False)
    if not isinstance(payload, dict) or "model_state" not in payload or "meta" not in payload:
        raise ValueError(f"Not an EyeScan checkpoint: {path}")
    return payload
