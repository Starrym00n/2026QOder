"""临时运行环境配置与显式 CPU/CUDA 测试覆盖。"""

import pytest
import torch
from PIL import Image

from tests.fixtures.networks import TinyNetwork, make_adapter
from xunzheng_inference.contracts import Manifest, Request
from xunzheng_inference.registry import Registry
from xunzheng_inference.runner import InferenceRunner
from xunzheng_inference.storage import LocalStorage, digest


@pytest.fixture(params=["cpu", "cuda:0"])
def device(request):
    """始终测试 CPU；仅在 CUDA 不可用时跳过对应参数用例。"""
    if request.param.startswith("cuda") and not torch.cuda.is_available():
        pytest.skip("CUDA not available; GPU not verified")
    return request.param


@pytest.fixture
def setup_model(tmp_path):
    """准备可信文件与合成模型注册辅助函数。"""
    storage = LocalStorage(tmp_path / "runtime")
    weights = tmp_path / "tiny.pt"
    torch.save(TinyNetwork().state_dict(), weights)
    weight_id = storage.register(weights, "weights")
    image = tmp_path / "image.png"
    Image.new("RGB", (8, 6), "white").save(image)
    image_id = storage.register(image, "inputs")
    registry = Registry(storage)
    registry.register_adapter("tiny", make_adapter)

    def build(task="detection", device="cpu", **changes):
        """返回已注册的模型清单及匹配的独立请求。"""
        manifest = Manifest(
            model_id="tiny",
            model_version=task,
            adapter_id="tiny",
            task_type=task,
            weights_file_id=weight_id,
            weights_hash=digest(weights),
            class_map_version="v1",
            classes={0: "background", 1: "synthetic"},
            background_id=0,
            transform_version="identity-v1",
            preprocessing={"mode": "whole_image", "scale": "0_1"},
            output_config={},
            code_revision="test-only",
            dependencies={"torch": str(torch.__version__)},
        )
        registry.register_model(manifest)
        request = Request(
            task_id="task",
            attempt_id=task,
            generation=1,
            trace_id="trace",
            file_id=image_id,
            model_id="tiny",
            model_version=task,
            task_type=task,
            device=device,
        )
        return manifest, Request.model_validate({**request.model_dump(), **changes})

    yield storage, registry, InferenceRunner(registry), build
    registry.close()
