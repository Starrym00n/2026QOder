"""契约、文件隔离及合成网络真实推理测试。"""

import json

import pytest
import torch
from PIL import Image
from pydantic import ValidationError

from tests.fixtures.networks import TinyNetwork, make_adapter
from xunzheng_inference.adapters.base import Prediction
from xunzheng_inference.adapters.pytorch import resolve_device
from xunzheng_inference.contracts import Detection, Request
from xunzheng_inference.errors import IntegrationError
from xunzheng_inference.runner import validate_prediction


@pytest.mark.parametrize("task", ["detection", "semantic_segmentation"])
def test_real_inference_and_reuse(setup_model, device, task):
    """检查真实推理坐标、模型复用及重复发布冲突。"""
    storage, registry, runner, build = setup_model
    manifest, request = build(task, device)
    result = runner.run(request)
    assert (result.image_width, result.image_height) == (8, 6)
    folder = storage.execution_path(request)
    assert json.loads((folder / "result.json").read_text())["weights_hash"] == manifest.weights_hash
    if task == "semantic_segmentation":
        with Image.open(storage.root / result.mask_file_id) as mask:
            assert mask.size == (8, 6)
            assert set(mask.get_flattened_data()) <= {0, 1}
    else:
        assert result.detections[0].bbox == (0, 0, 8, 6)
    first = registry.acquire(request, manifest)
    second = Request.model_validate({**request.model_dump(), "attempt_id": "second"})
    runner.run(second)
    assert registry.acquire(second, manifest) is first
    assert not first.model.training
    assert all(not p.requires_grad for p in first.model.parameters())
    with pytest.raises(IntegrationError, match="ARTIFACT_CONFLICT"):
        runner.run(request)


def test_contract_rejects_unsafe_and_unknown_fields():
    """未知契约版本及非有限分数必须在边界拒绝。"""
    with pytest.raises(ValidationError):
        Request(schema_version="future", task_id="../bad")
    with pytest.raises(ValidationError):
        Detection(class_id=1, score=float("nan"), bbox=(0, 0, 1, 1))


@pytest.mark.parametrize(
    "change,code",
    [
        ({"model_id": "absent"}, "MODEL_NOT_REGISTERED"),
        ({"task_type": "semantic_segmentation"}, "MODEL_TASK_MISMATCH"),
        ({"task_type": "instance_segmentation"}, "TASK_NOT_SUPPORTED"),
    ],
)
def test_model_errors(setup_model, change, code):
    """模型或任务能力不匹配时不得发布产物。"""
    storage, registry, runner, build = setup_model
    _, request = build(**change)
    with pytest.raises(IntegrationError, match=code):
        runner.run(request)
    assert not storage.execution_path(request).exists()


def test_file_tampering_and_missing_weights(setup_model):
    """区分文件篡改与文件不可用的错误码。"""
    storage, registry, runner, build = setup_model
    manifest, request = build()
    path = storage.resolve(manifest.weights_file_id, "weights")
    path.write_bytes(b"changed")
    with pytest.raises(IntegrationError, match="FILE_HASH_MISMATCH"):
        runner.run(request)
    path.unlink()
    with pytest.raises(IntegrationError, match="FILE_UNAVAILABLE"):
        runner.run(request)


def test_manifest_hash_and_version_conflict(setup_model):
    """拒绝相同版本的冲突登记和摘要不匹配的权重。"""
    _, registry, _, build = setup_model
    manifest, request = build()
    changed = manifest.model_copy(update={"weights_hash": "0" * 64})
    with pytest.raises(IntegrationError, match="MODEL_VERSION_CONFLICT"):
        registry.register_model(changed)
    with pytest.raises(IntegrationError, match="WEIGHTS_HASH_MISMATCH"):
        registry.acquire(request, changed)


def test_invalid_results(setup_model):
    """对发布前的类别、检测框和掩膜逐项校验。"""
    _, _, _, build = setup_model
    manifest, _ = build()
    image = Image.new("RGB", (8, 6))
    for class_id, box, code in [(9, (0, 0, 1, 1), "CLASS"), (1, (0, 0, 20, 1), "BOX")]:
        prediction = Prediction(detections=[Detection(class_id=class_id, score=0.5, bbox=box)])
        with pytest.raises(IntegrationError, match=f"RESULT_{code}_INVALID"):
            validate_prediction(prediction, manifest, image)
    semantic, _ = build("semantic_segmentation")
    for mask in [Image.new("L", (1, 1)), Image.new("RGB", (8, 6))]:
        with pytest.raises(IntegrationError, match="RESULT_MASK_INVALID"):
            validate_prediction(Prediction(mask=mask), semantic, image)
    with pytest.raises(IntegrationError, match="RESULT_CLASS_INVALID"):
        validate_prediction(Prediction(mask=Image.new("L", (8, 6), 9)), semantic, image)


def test_restricted_weight_format_and_parameter_mismatch(tmp_path):
    """加载时拒绝训练容器和结构不匹配的参数。"""
    from xunzheng_inference.contracts import Manifest

    # 此失败测试直接调用加载方法；格式校验先于模型清单使用。
    path = tmp_path / "bad.pt"
    adapter = make_adapter()
    torch.save({"format": "training", "model": TinyNetwork().state_dict()}, path)
    with pytest.raises(IntegrationError, match="WEIGHTS_FORMAT_INVALID"):
        adapter.load(Manifest.model_construct(), path, "cpu")
    torch.save({"wrong": torch.zeros(1)}, path)
    with pytest.raises(RuntimeError):
        adapter.load(Manifest.model_construct(), path, "cpu")
    assert adapter.model is None


def test_device_explicit_failures(monkeypatch):
    """指定设备无效或不可用时失败，不允许静默降级。"""
    monkeypatch.setattr(torch.cuda, "is_available", lambda: False)
    with pytest.raises(IntegrationError, match="DEVICE_UNAVAILABLE"):
        resolve_device("cuda")
    with pytest.raises(IntegrationError, match="DEVICE_INVALID"):
        resolve_device("npu")
    monkeypatch.setattr(torch.cuda, "is_available", lambda: True)
    monkeypatch.setattr(torch.cuda, "device_count", lambda: 1)
    with pytest.raises(IntegrationError, match="DEVICE_UNAVAILABLE"):
        resolve_device("cuda:4")


def test_adapter_failure_not_cached(setup_model, monkeypatch):
    """模型加载失败后仍允许重新尝试，不缓存半初始化实例。"""
    _, registry, runner, build = setup_model
    manifest, request = build()
    from xunzheng_inference.adapters.pytorch import TorchAdapter

    original = TorchAdapter.load

    def fail(*args):
        """注入预期异常，检查失败路径而不更改被测业务条件。"""
        raise RuntimeError("bad weights")

    monkeypatch.setattr(TorchAdapter, "load", fail)
    with pytest.raises(IntegrationError, match="EXECUTION_FAILED"):
        runner.run(request)
    monkeypatch.setattr(TorchAdapter, "load", original)
    assert registry.acquire(request, manifest).model is not None


def test_failed_prediction_does_not_publish(setup_model, monkeypatch):
    """错误掩膜不得留下成功产物。"""
    storage, registry, runner, build = setup_model
    manifest, request = build("semantic_segmentation")
    adapter = registry.acquire(request, manifest)
    monkeypatch.setattr(adapter, "predict", lambda image: Prediction(mask=Image.new("L", (1, 1))))
    with pytest.raises(IntegrationError, match="RESULT_MASK_INVALID"):
        runner.run(request)
    assert not storage.execution_path(request).exists()


def test_missing_adapter_and_unsupported_preprocessing(setup_model):
    """缺少可信适配器或使用未实现预处理时明确拒绝。"""
    from xunzheng_inference.registry import Registry

    storage, registry, runner, build = setup_model
    manifest, request = build()
    empty = Registry(storage)
    empty.register_model(manifest)
    with pytest.raises(IntegrationError, match="ADAPTER_NOT_REGISTERED"):
        empty.acquire(request, manifest)
    changed = manifest.model_copy(
        update={
            "model_version": "tiled",
            "preprocessing": {"mode": "tiles"},
        }
    )
    registry.register_model(changed)
    request = Request.model_validate({**request.model_dump(), "model_version": "tiled"})
    with pytest.raises(IntegrationError, match="PREPROCESSING_NOT_SUPPORTED"):
        runner.run(request)
