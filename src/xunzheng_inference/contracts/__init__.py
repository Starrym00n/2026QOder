"""经过校验的公共契约，不依赖模型运行时。"""

from .models import Detection, Manifest, Request, Result, StrictContract, TrainingConfig

__all__ = ["Detection", "Manifest", "Request", "Result", "StrictContract", "TrainingConfig"]
