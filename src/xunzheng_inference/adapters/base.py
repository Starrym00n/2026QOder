"""框架无关的预测结果与生命周期协议。"""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from PIL import Image

from ..contracts import Detection, Manifest


@dataclass(frozen=True)
class MaskInstance:
    """单个实例的掩膜；掩膜已裁剪到外接框，偏移为原图像素坐标。"""

    detection: Detection
    mask: Image.Image
    offset: tuple[int, int]


@dataclass
class Prediction:
    """持久化产物前，承载原图坐标系下的预测结果。"""

    detections: list[Detection] = field(default_factory=list)
    mask: Image.Image | None = None
    instances: list[MaskInstance] = field(default_factory=list)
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


class SegmentationAdapter(Adapter, Protocol):
    """额外暴露可配置阈值与 NMS 参数的实例分割适配器。"""

    def predict_instances(
        self, image: Image.Image, conf: float, iou: float, max_det: int
    ) -> Prediction:
        """按指定阈值返回原图坐标系下的实例掩膜。"""
        ...
