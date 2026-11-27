"""可选 PyTorch 运行时，使用显式模型工厂与图像变换。"""

import importlib
import re
from collections.abc import Callable
from pathlib import Path
from time import perf_counter
from typing import Any

from PIL import Image

from ..contracts import Manifest
from ..errors import IntegrationError
from .base import Prediction


def require_torch() -> Any:
    """延迟导入 torch，保持基础包不依赖模型运行时。"""
    try:
        return importlib.import_module("torch")
    except ImportError as exc:
        raise IntegrationError("TORCH_NOT_INSTALLED") from exc


def resolve_device(name: str) -> Any:
    """解析 CPU/CUDA 设备，不静默回退到其他设备。"""
    if not re.fullmatch(r"cpu|cuda(?::[0-9]+)?", name):
        raise IntegrationError("DEVICE_INVALID")
    torch = require_torch()
    if name.startswith("cuda"):
        index = 0
        if ":" in name:
            index = int(name.split(":")[1])
        if not torch.cuda.is_available() or index >= torch.cuda.device_count():
            raise IntegrationError("DEVICE_UNAVAILABLE")
        return torch.device(f"cuda:{index}")
    return torch.device("cpu")


class TorchAdapter:
    """组合网络工厂与显式预处理、解码钩子。"""

    def __init__(
        self,
        factory: Callable[[Manifest], Any],
        preprocess: Callable[[Image.Image, Manifest, Any], Any],
        decode: Callable[[Any, Image.Image, Manifest], Prediction],
    ) -> None:
        """保留可信工厂和变换钩子，运行时实例在加载时建立。"""
        self.factory = factory
        self.preprocess = preprocess
        self.decode = decode
        self.model: Any = None
        self.manifest: Manifest | None = None
        self.device: Any = None

    def load(self, manifest: Manifest, weights: Path, device: str) -> None:
        """仅加载纯张量 state_dict，并冻结推理实例。"""
        torch = require_torch()
        target_device = resolve_device(device)
        # 改编自: https://docs.pytorch.org/docs/2.9/notes/serialization.html
        state = torch.load(weights, map_location="cpu", weights_only=True)
        if not isinstance(state, dict):
            raise IntegrationError("WEIGHTS_FORMAT_INVALID")
        for key, value in state.items():
            if not isinstance(key, str) or not isinstance(value, torch.Tensor):
                raise IntegrationError("WEIGHTS_FORMAT_INVALID")
        model = self.factory(manifest)
        model.load_state_dict(state, strict=True)
        model.to(device=target_device, dtype=torch.float32)
        model.eval()
        model.requires_grad_(False)
        self.model = model
        self.device = target_device
        self.manifest = manifest.model_copy(deep=True)

    def predict(self, image: Image.Image) -> Prediction:
        """禁用自动求导，执行模型专用变换与 FP32 推理。"""
        if self.model is None or self.manifest is None:
            raise IntegrationError("MODEL_NOT_READY")
        torch = require_torch()
        timings: dict[str, float] = {}
        with torch.inference_mode():
            self._sync()
            started = perf_counter()
            inputs = self.preprocess(image, self.manifest, self.device)
            self._sync()
            timings["preprocess"] = (perf_counter() - started) * 1000
            started = perf_counter()
            output = self.model(inputs)
            self._sync()
            timings["forward"] = (perf_counter() - started) * 1000
            started = perf_counter()
            prediction = self.decode(output, image, self.manifest)
            self._sync()
            timings["postprocess"] = (perf_counter() - started) * 1000
            prediction.timings_ms = timings
            return prediction

    def _sync(self) -> None:
        """计时前等待 CUDA 完成，CPU 不需要同步。"""
        if self.device.type == "cuda":
            require_torch().cuda.synchronize(self.device)

    def close(self) -> None:
        """释放当前适配器的模型引用，不清空全局 GPU 缓存。"""
        self.model = None
        self.manifest = None
