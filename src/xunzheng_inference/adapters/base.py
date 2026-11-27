"""框架无关的预测结果与生命周期协议。"""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from PIL import Image

from ..contracts import Detection, Manifest


@dataclass
class Prediction:
    """持久化产物前，承载原图坐标系下的预测结果。"""

    detections: list[Detection] = field(default_factory=list)
    mask: Image.Image | None = None
    timings_ms: dict[str, float] = field(default_factory=dict)


class Adapter(Protocol):
    """实现单个模型的预处理与输出解释。"""

    def load(self, manifest: Manifest, weights: Path, device: str) -> None:
        """加载一个已验证的模型版本。"""
        ...

    def predict(self, image: Image.Image) -> Prediction:
        """基于标准方向原图坐标进行预测。"""
        ...

    def close(self) -> None:
        """释放所持有的模型资源。"""
        ...
