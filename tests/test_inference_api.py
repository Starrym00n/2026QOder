"""同步推理接口的边界、权限与错误映射测试；不加载真实权重。"""

import asyncio
import base64
import io
import json
from pathlib import Path

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from PIL import Image
from starlette.requests import Request as HTTPRequest

from xunzheng_backend.app import create_app
from xunzheng_backend.inference import (
    InferenceResponse,
    InferenceWorker,
    decode_upload,
    media_type,
    read_image_body,
)
from xunzheng_backend.training import TrainingService
from xunzheng_inference.adapters.base import MaskInstance
from xunzheng_inference.contracts import Detection
from xunzheng_inference.errors import IntegrationError
from xunzheng_inference.gadaseg import (
    MAX_DET,
    MODEL_ID,
    MODEL_VERSION,
    NMS_IOU,
    WEIGHTS_SHA256,
)

TOKEN = "test-operator-token"
URL = "/api/v1/projects/p1/inference"


def _png(width: int = 8, height: int = 6) -> bytes:
    """生成用于上传边界测试的最小 PNG。"""
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), "white").save(buffer, format="PNG")
    return buffer.getvalue()


class FakeInference:
    """记录调用参数并返回固定结构，用于隔离 onnxruntime。"""

    def __init__(self) -> None:
        self.calls: list[tuple[tuple[int, int], float, str]] = []
        self.error: Exception | None = None
        self.warmed = False
        self.closed = False

    def warmup(self) -> None:
        """模拟启动时创建会话，不加载真实模型。"""
        self.warmed = True

    def infer(self, image: Image.Image, conf: float, device: str) -> InferenceResponse:
        self.calls.append((image.size, conf, device))
        if self.error is not None:
            raise self.error
        return InferenceResponse(
            model_id=MODEL_ID,
            model_version=MODEL_VERSION,
            model_sha256_prefix=WEIGHTS_SHA256[:12],
            device=device,
            image={"width": image.width, "height": image.height},
            conf=conf,
            iou=NMS_IOU,
            max_det=MAX_DET,
            instances=[],
            timings_ms={"total": 1.0},
        )

    def close(self) -> None:
        self.closed = True


@pytest.fixture
def backend(tmp_path):
    """挂载限定项目范围的推理接口。"""
    fake = FakeInference()
    app = create_app(
        TrainingService(tmp_path / "training"),
        TOKEN,
        frozenset({"p1"}),
        fake,
    )
    with TestClient(app) as client:
        yield client, fake


def _headers(content_type: str = "image/png") -> dict[str, str]:
    return {"Authorization": f"Bearer {TOKEN}", "Content-Type": content_type}


def test_inference_accepts_raw_png(backend):
    client, fake = backend
    response = client.post(URL, headers=_headers(), content=_png())
    assert response.status_code == 200
    assert response.headers["X-Request-ID"]
    body = response.json()
    assert body["schema_version"] == "1.0"
    assert body["model_id"] == MODEL_ID
    assert body["model_sha256_prefix"] == WEIGHTS_SHA256[:12]
    assert body["image"] == {"width": 8, "height": 6}
    assert body["instances"] == []
    assert fake.calls == [((8, 6), 0.25, "cpu")]
    assert fake.warmed is True


def test_inference_requires_token_and_project_scope(backend):
    client, _ = backend
    unsigned = client.post(URL, headers={"Content-Type": "image/png"}, content=_png())
    assert unsigned.status_code == 401
    forbidden = client.post(
        URL.replace("/p1/", "/p2/"), headers=_headers(), content=_png()
    )
    assert forbidden.status_code == 403 and forbidden.json()["error_code"] == "PROJECT_FORBIDDEN"


def test_inference_rejects_unsupported_content_type(backend):
    client, _ = backend
    response = client.post(URL, headers=_headers("text/plain"), content=_png())
    assert response.status_code == 415
    assert response.json()["error_code"] == "IMAGE_TYPE_UNSUPPORTED"


def test_inference_accepts_content_type_parameters(backend):
    client, _ = backend
    response = client.post(URL, headers=_headers("image/png; charset=binary"), content=_png())
    assert response.status_code == 200


def test_inference_rejects_broken_and_empty_images(backend):
    client, _ = backend
    broken = client.post(URL, headers=_headers(), content=b"not-an-image")
    assert broken.status_code == 422 and broken.json()["error_code"] == "IMAGE_INVALID"
    empty = client.post(URL, headers=_headers(), content=b"")
    assert empty.status_code == 422 and empty.json()["error_code"] == "IMAGE_INVALID"


def test_inference_rejects_invalid_query_parameters(backend):
    client, _ = backend
    assert client.post(f"{URL}?conf=0", headers=_headers(), content=_png()).status_code == 422
    assert client.post(f"{URL}?conf=0.001", headers=_headers(), content=_png()).status_code == 422
    assert client.post(f"{URL}?conf=0.05", headers=_headers(), content=_png()).status_code == 200
    assert client.post(f"{URL}?device=gpu", headers=_headers(), content=_png()).status_code == 422


def test_worker_rejects_conf_below_display_floor(tmp_path):
    """评测口径 0.001 不通过接口下限，也不允许直接调用 Worker 绕过。"""
    worker = InferenceWorker(tmp_path / "runtime", tmp_path / "missing.onnx")
    try:
        with pytest.raises(IntegrationError, match="INFERENCE_PARAMETER_INVALID"):
            worker.infer(Image.new("RGB", (8, 8)), 0.001, "cpu")
    finally:
        worker.close()


def test_inference_maps_domain_and_internal_errors(backend):
    client, fake = backend
    fake.error = IntegrationError("MODEL_UNAVAILABLE")
    unavailable = client.post(URL, headers=_headers(), content=_png())
    assert unavailable.status_code == 503
    assert unavailable.json()["error_code"] == "MODEL_UNAVAILABLE"
    assert "gadaseg" not in unavailable.text

    fake.error = RuntimeError("secret internal path")
    internal = client.post(URL, headers=_headers(), content=_png())
    assert internal.status_code == 500
    assert internal.json()["error_code"] == "INTERNAL_ERROR"
    assert "secret" not in internal.text


def test_decode_upload_enforces_pixel_and_format_limits():
    data = _png(20, 20)
    with pytest.raises(IntegrationError, match="IMAGE_PIXELS_EXCEEDED"):
        decode_upload(data, max_pixels=100)
    with pytest.raises(IntegrationError, match="IMAGE_INVALID"):
        decode_upload(b"not-an-image")


def test_read_image_body_stops_at_limit():
    async def receive():
        return {"type": "http.request", "body": b"0123456789", "more_body": False}

    request = HTTPRequest(
        {"type": "http", "method": "POST", "path": "/", "headers": []}, receive
    )
    with pytest.raises(HTTPException) as caught:
        asyncio.run(read_image_body(request, limit=5))
    assert caught.value.status_code == 413


def test_read_image_body_rejects_declared_length_without_reading():
    async def receive():
        raise AssertionError("body should not be read")

    request = HTTPRequest(
        {
            "type": "http",
            "method": "POST",
            "path": "/",
            "headers": [(b"content-length", b"6")],
        },
        receive,
    )
    with pytest.raises(HTTPException) as caught:
        asyncio.run(read_image_body(request, limit=5))
    assert caught.value.status_code == 413


def test_media_type_ignores_parameters():
    assert media_type("image/png; charset=binary") == "image/png"
    assert media_type(None) == ""


def test_response_mask_is_transparent_outside_instance(tmp_path):
    """返回的掩膜必须是 LA：背景 alpha=0、前景 alpha=255，面积不变。"""
    mask = Image.new("1", (4, 4), 0)
    for x in range(2):
        for y in range(2):
            mask.putpixel((x, y), 255)
    detection = Detection(class_id=0, score=0.9, bbox=(0.0, 0.0, 4.0, 4.0))
    worker = InferenceWorker(tmp_path / "runtime", tmp_path / "missing.onnx")
    try:
        response = worker._response(
            Image.new("RGB", (4, 4)),
            [MaskInstance(detection=detection, mask=mask, offset=(0, 0))],
            0.25,
            "cpu",
            {},
        )
    finally:
        worker.close()
    png = Image.open(io.BytesIO(base64.b64decode(response.instances[0].mask.data)))
    assert png.mode == "LA"
    alpha = png.getchannel("A")
    assert alpha.getpixel((0, 0)) == 255
    assert alpha.getpixel((3, 3)) == 0
    assert alpha.histogram()[255] == 4
    assert alpha.histogram()[0] == 12


def test_worker_checks_model_presence_and_hash(tmp_path):
    missing = InferenceWorker(tmp_path / "runtime-a", tmp_path / "missing.onnx")
    try:
        with pytest.raises(IntegrationError, match="MODEL_UNAVAILABLE"):
            missing.infer(Image.new("RGB", (8, 8)), 0.25, "cpu")
    finally:
        missing.close()

    model = tmp_path / "gadaseg.onnx"
    model.write_bytes(b"not-the-registered-weights")
    worker = InferenceWorker(tmp_path / "runtime-b", model)
    try:
        with pytest.raises(IntegrationError, match="WEIGHTS_HASH_MISMATCH"):
            worker.infer(Image.new("RGB", (8, 8)), 0.25, "cpu")
    finally:
        worker.close()


def test_worker_rejects_invalid_device(tmp_path):
    worker = InferenceWorker(tmp_path / "runtime", Path("missing.onnx"))
    try:
        with pytest.raises(IntegrationError, match="DEVICE_INVALID"):
            worker.infer(Image.new("RGB", (8, 8)), 0.25, "tpu")
    finally:
        worker.close()


def test_app_starts_without_model_and_reports_503(tmp_path):
    """预热失败只记录稳定错误码，健康检查仍可用，推理按原映射返回 503。"""
    worker = InferenceWorker(tmp_path / "runtime", tmp_path / "missing.onnx")
    app = create_app(
        TrainingService(tmp_path / "training"), TOKEN, frozenset({"p1"}), worker
    )
    with TestClient(app) as client:
        assert client.get("/api/v1/health").status_code == 200
        response = client.post(URL, headers=_headers(), content=_png())
        assert response.status_code == 503
        assert response.json()["error_code"] == "MODEL_UNAVAILABLE"
        assert app.state.inference_warmup_error == "MODEL_UNAVAILABLE"

    records = [
        json.loads(line)
        for path in (tmp_path / "logs").glob("*.jsonl")
        for line in path.read_text(encoding="utf-8").splitlines()
    ]
    warmup = [item for item in records if item.get("stage") == "inference_warmup"]
    assert warmup and warmup[-1]["error_code"] == "MODEL_UNAVAILABLE"
    assert str(tmp_path) not in json.dumps(records, ensure_ascii=False)


def test_default_model_path_is_independent_of_cwd(tmp_path, monkeypatch):
    """从其他工作目录启动时，默认模型仍相对仓库根目录解析。"""
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("XUNZHENG_MODEL_PATH", raising=False)
    app = create_app(TrainingService(tmp_path / "training"), TOKEN, frozenset({"p1"}))
    expected = Path(__file__).resolve().parents[1] / "models/gadaseg-t10-r800.onnx"
    assert app.state.inference.model_path == expected.resolve()
    app.state.inference.close()


def test_model_path_can_be_overridden_by_environment(tmp_path, monkeypatch):
    """部署可用 XUNZHENG_MODEL_PATH 覆盖默认权重位置。"""
    custom = tmp_path / "custom.onnx"
    monkeypatch.setenv("XUNZHENG_MODEL_PATH", str(custom))
    app = create_app(TrainingService(tmp_path / "training"), TOKEN, frozenset({"p1"}))
    assert app.state.inference.model_path == custom.resolve()
    app.state.inference.close()