"""HTTP 授权与 API 到训练 Worker 的真实交接测试。"""

import json

import pytest
import torch
from fastapi.testclient import TestClient

from tests.fixtures.inference import StubInference
from tests.fixtures.networks import TinyTrainingAdapter
from xunzheng_backend.app import create_app
from xunzheng_backend.training import Recipe, TrainingPlan, TrainingService
from xunzheng_backend.worker import TrainingWorker
from xunzheng_inference.errors import IntegrationError

TOKEN = "test-operator-token"
HEADERS = {"Authorization": f"Bearer {TOKEN}"}
URL = "/api/v1/projects/p1/training-plans/validate"


def batches(dataset_id, phase, config):
    """提供显式分离的合成训练批次与验证批次。"""
    if phase == "train":
        value = 0.25
    else:
        value = 0.75
    yield torch.full((1, 3, 4, 4), value), torch.zeros(1, 4, 4, dtype=torch.long)


@pytest.fixture
def backend(tmp_path):
    """创建限定范围的服务，HTTP 层不执行模型工厂。"""
    recipe = Recipe(
        "tiny", "tiny", "v1", frozenset({"p1"}), frozenset({"data"}), TinyTrainingAdapter, batches
    )
    service = TrainingService(tmp_path / "training", (recipe,))
    with TestClient(
        create_app(service, TOKEN, frozenset({"p1"}), StubInference())
    ) as client:
        yield client, service


def test_api_worker_real_training(backend):
    """验证计划校验不启动训练，独立 Worker 才写入真实检查点。"""
    client, service = backend
    response = client.post(URL, headers=HEADERS, json={"recipe_id": "tiny", "dataset_id": "data"})
    assert response.status_code == 200
    assert response.headers["X-Request-ID"]
    plan = TrainingPlan.model_validate(response.json())
    assert not (service.root / "p1" / plan.run_id).exists()
    worker = TrainingWorker(service)
    result = worker.execute(plan)
    directory = service.root / "p1" / plan.run_id
    assert result["steps"] == 1 and result["status"] == "succeeded"
    phases = []
    for metric in result["metrics"]:
        phases.append(metric["phase"])
    assert phases == ["train", "validation"]
    checkpoint = torch.load(directory / "latest.pt", weights_only=True)
    assert checkpoint["step"] == 1 and checkpoint["epoch"] == 1
    assert json.loads((directory / "result.json").read_text())["run_id"] == plan.run_id
    with pytest.raises(IntegrationError, match="TRAINING_RUN_CONFLICT"):
        worker.execute(plan)


def test_auth_scope_and_validation(backend):
    """逐项检查认证、项目范围和非法请求的稳定响应。"""
    client, _ = backend
    body = {"recipe_id": "tiny", "dataset_id": "data"}
    assert client.get("/api/v1/health").status_code == 200
    unauthorized = client.post(URL, json=body)
    assert unauthorized.status_code == 401
    assert unauthorized.headers["WWW-Authenticate"] == "Bearer"
    assert unauthorized.json() == {
        "error_code": "UNAUTHORIZED",
        "request_id": unauthorized.headers["X-Request-ID"],
    }
    assert client.post(URL.replace("p1", "p2"), headers=HEADERS, json=body).status_code == 403
    response = client.post(URL, headers=HEADERS, json={**body, "output_dir": "secret"})
    assert response.status_code == 422 and "secret" not in response.text
    assert client.post(URL, headers=HEADERS, json={**body, "epochs": 0}).status_code == 422
    response = client.post(URL, headers=HEADERS, json={**body, "dataset_id": "other"})
    assert response.status_code == 404
    assert client.post(URL, headers=HEADERS, json={**body, "recipe_id": "other"}).status_code == 404
    response = client.get("/api/v1/projects/p1/training-recipes", headers=HEADERS)
    assert response.json()[0]["recipe_id"] == "tiny"


def test_projects_environment_trims_whitespace(monkeypatch, tmp_path):
    """环境白名单忽略分隔符周围的空白，并拒绝未知项目。"""
    monkeypatch.setenv("XUNZHENG_PROJECTS", " p1, , p2 ")
    with TestClient(
        create_app(TrainingService(tmp_path / "training"), TOKEN, inference=StubInference())
    ) as client:
        url = "/api/v1/projects/{}/training-recipes"
        assert client.get(url.format("p2"), headers=HEADERS).status_code == 200
        denied = client.get(url.format("p3"), headers=HEADERS)
        assert denied.status_code == 403
        assert denied.json()["error_code"] == "PROJECT_FORBIDDEN"


def test_auth_unconfigured(monkeypatch, tmp_path):
    """未配置认证时只允许公开健康检查。"""
    monkeypatch.delenv("XUNZHENG_API_TOKEN", raising=False)
    with TestClient(
        create_app(TrainingService(tmp_path / "training"), inference=StubInference())
    ) as client:
        assert client.get("/api/v1/health").status_code == 200
        assert client.get("/api/v1/projects/p1/training-recipes").status_code == 503


def test_worker_failure_record_and_no_false_success(backend):
    """空数据失败只保留失败记录，不发布成功状态。"""
    _, service = backend
    recipe = service.recipes["tiny"]
    empty = Recipe(
        "empty",
        "tiny",
        "v1",
        recipe.projects,
        recipe.datasets,
        TinyTrainingAdapter,
        lambda *args: iter(()),
    )
    service.recipes["empty"] = empty
    from xunzheng_backend.training import TrainingRequest

    plan = service.plan("p1", TrainingRequest(recipe_id="empty", dataset_id="data"))
    with pytest.raises(IntegrationError, match="DATASET_SPLIT_EMPTY"):
        TrainingWorker(service).execute(plan)
    directory = service.root / "p1" / plan.run_id
    assert (directory / "failure.json").exists()
    assert not (directory / "result.json").exists()


def test_internal_errors_are_sanitized(backend, monkeypatch):
    """内部异常不能通过 HTTP 泄露私密内容。"""
    client, service = backend

    def fail(*args):
        """注入预期异常，检查失败路径而不更改被测业务条件。"""
        raise RuntimeError("private credential")

    monkeypatch.setattr(service, "plan", fail)
    response = client.post(URL, headers=HEADERS, json={"recipe_id": "tiny", "dataset_id": "data"})
    assert response.status_code == 500 and "private credential" not in response.text
    assert response.json()["request_id"] == response.headers["X-Request-ID"]
