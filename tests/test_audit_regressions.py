"""回归验证协作者清单中已确认的边界缺陷，不启动业务训练。"""

import json
from unittest.mock import patch

import numpy as np
import pytest
import torch
from fastapi.testclient import TestClient
from pydantic import ValidationError

from tests.fixtures.inference import StubInference
from tests.fixtures.networks import TinyTrainingAdapter
from xunzheng_backend.app import create_app
from xunzheng_backend.training import Recipe, TrainingRequest, TrainingService
from xunzheng_backend.worker import TrainingWorker
from xunzheng_inference.errors import IntegrationError
from xunzheng_inference.settings import Settings
from xunzheng_inference.training.checkpoints import _cpu_snapshot, _restore_rng, _rng_state


class FrozenAdapter(TinyTrainingAdapter):
    """只冻结卷积权重，保留bias以验证部分参数微调。"""

    def build_model(self, config):
        """返回具有冻结参数和可训练参数的合成模型。"""
        model = super().build_model(config)
        model.conv.weight.requires_grad_(False)
        return model


def test_worker_accepts_frozen_parameters(tmp_path):
    """验证Worker能处理冻结参数而非仅验证手工筛选的优化器。"""
    def batches(*args):
        """每个显式阶段提供单批合成数据。"""
        yield torch.ones(1, 3, 4, 4), torch.zeros(1, 4, 4, dtype=torch.long)

    recipe = Recipe("r", "m", "v1", frozenset({"p"}), frozenset({"d"}), FrozenAdapter, batches)
    service = TrainingService(tmp_path, (recipe,))
    plan = service.plan("p", TrainingRequest(recipe_id="r", dataset_id="d"))
    assert TrainingWorker(service).execute(plan)["status"] == "succeeded"


def test_http_failure_uses_registered_log_event(tmp_path):
    """真实500响应的日志保持stage_failed，而不是被降级为diagnostic。"""
    app = create_app(TrainingService(tmp_path / "training"), inference=StubInference())

    @app.get("/synthetic-failure")
    def fail():
        """只在测试应用内产生受控异常。"""
        raise RuntimeError("synthetic")

    with TestClient(app) as client:
        response = client.get("/synthetic-failure")
        assert response.status_code == 500
        assert response.json()["error_code"] == "INTERNAL_ERROR"
    records = [json.loads(line) for path in (tmp_path / "logs").glob("*.jsonl")
               for line in path.read_text(encoding="utf-8").splitlines()]
    assert any(record["event"] == "stage_failed" for record in records)


def test_route_errors_keep_contract(tmp_path):
    """路由级错误也应带稳定错误码和一致的请求标识。"""
    with TestClient(
        create_app(TrainingService(tmp_path / "training"), inference=StubInference())
    ) as client:
        for method, path, status, code in (
            ("GET", "/missing", 404, "ROUTE_NOT_FOUND"),
            ("POST", "/api/v1/health", 405, "METHOD_NOT_ALLOWED"),
        ):
            response = client.request(method, path)
            assert response.status_code == status
            assert response.json() == {
                "error_code": code, "request_id": response.headers["X-Request-ID"]
            }


def test_recipe_and_log_level_fail_at_registration(tmp_path):
    """可信配置中的非法字段也应在启动时失败，而不是推迟到HTTP请求。"""
    recipe = Recipe("r", "m", "1.0.0", frozenset({"p"}), frozenset({"d"}),
                    TinyTrainingAdapter, lambda *args: [])
    with pytest.raises(ValidationError):
        TrainingService(tmp_path, (recipe,))
    with pytest.raises(ValidationError):
        Settings(log_level="NO_SUCH_LEVEL")


def test_worker_failure_record_io_keeps_original_error(tmp_path):
    """磁盘故障不能覆盖训练原始错误或阻止失败日志。"""
    recipe = Recipe("r", "m", "v1", frozenset({"p"}), frozenset({"d"}),
                    TinyTrainingAdapter, lambda *args: [])
    service = TrainingService(tmp_path, (recipe,))
    plan = service.plan("p", TrainingRequest(recipe_id="r", dataset_id="d"))
    with (
        patch.object(TrainingWorker, "_train", side_effect=IntegrationError("LOSS_NONFINITE")),
        patch("xunzheng_backend.worker.atomic_json", side_effect=OSError("synthetic")),
        patch("xunzheng_backend.worker.emit") as emit,
    ):
        with pytest.raises(IntegrationError, match="LOSS_NONFINITE"):
            TrainingWorker(service).execute(plan)
        assert emit.call_args_list[0].kwargs["error_code"] == "LOSS_NONFINITE"


def test_numpy_rng_and_cpu_snapshot_roundtrip():
    """NumPy随机轨迹可恢复，CPU回滚副本不共享可变张量。"""
    original = np.random.get_state()
    try:
        np.random.seed(42)
        state = _rng_state("cpu")
        expected = np.random.random(4)
        _restore_rng(state)
        assert np.array_equal(expected, np.random.random(4))
        value = torch.ones(2)
        snapshot = _cpu_snapshot({"value": value})
        value.zero_()
        assert snapshot["value"].tolist() == [1, 1]
        assert snapshot["value"].device.type == "cpu"
    finally:
        np.random.set_state(original)


def test_explicit_empty_token_does_not_use_environment(monkeypatch):
    """显式禁用认证配置不应回退到环境中的旧令牌。"""
    monkeypatch.setenv("XUNZHENG_API_TOKEN", "environment-token")
    assert create_app(token="").state.token == ""


def test_device_alias_reuses_cached_adapter(setup_model):
    """仅验证缓存别名，不把模拟缓存命中当作CUDA实测。"""
    _, registry, _, build = setup_model
    manifest, request = build()
    sentinel = object()
    registry._instances[(manifest.model_id, manifest.model_version, "cuda:0")] = sentinel
    try:
        alias = request.model_copy(update={"device": "cuda"})
        assert registry.acquire(alias, manifest) is sentinel
    finally:
        registry._instances.clear()


def test_publish_race_keeps_conflict_code(setup_model, monkeypatch):
    """在rename竞争窗口注入目标创建，验证冲突错误码而非笼统失败。"""
    _, _, runner, build = setup_model
    _, request = build()

    def conflict(source, destination):
        """模拟另一个发布者先建立目标，不实际运行多个进程。"""
        destination.mkdir()
        raise FileExistsError("synthetic race")

    monkeypatch.setattr("xunzheng_inference.runner.os.rename", conflict)
    with pytest.raises(IntegrationError, match="ARTIFACT_CONFLICT"):
        runner.run(request)


def test_cli_duplicate_models_fail(setup_model, tmp_path, monkeypatch, capsys):
    """CLI不能把重复的模型版本清单报告为有效。"""
    from xunzheng_inference.cli import main

    _, _, _, build = setup_model
    manifest, _ = build()
    models = tmp_path / "models.json"
    models.write_text(json.dumps([manifest.model_dump(mode="json")] * 2), encoding="utf-8")
    settings = tmp_path / "settings.json"
    settings.write_text("{}", encoding="utf-8")
    monkeypatch.setattr("sys.argv", ["xunzheng", "check", "--models", str(models),
                                     "--settings", str(settings)])
    assert main() == 1
    assert json.loads(capsys.readouterr().out)["error_code"] == "MODEL_VERSION_CONFLICT"
