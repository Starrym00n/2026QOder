"""文件攻击、原子写入失败清理与日志输出行为测试。"""

import json
import subprocess
import sys

import pytest
from PIL import Image
from pydantic import ValidationError

from xunzheng_inference.errors import IntegrationError
from xunzheng_inference.logging_config import configure_logging, emit
from xunzheng_inference.settings import Settings


def test_path_traversal_and_exif(setup_model, tmp_path):
    """验证路径隔离和标准方向图像尺寸。"""
    storage, _, _, _ = setup_model
    with pytest.raises(ValidationError):
        storage.resolve("../secret", "inputs")
    source = tmp_path / "rotated.jpg"
    image = Image.new("RGB", (8, 6))
    exif = Image.Exif()
    exif[274] = 6
    image.save(source, exif=exif)
    file_id = storage.register(source, "inputs")
    assert storage.read_image(file_id).size == (6, 8)
    record_path = storage.root / "files" / f"{file_id}.json"
    record = json.loads(record_path.read_text())
    record["relative_path"] = "../../secret"
    record_path.write_text(json.dumps(record))
    with pytest.raises(IntegrationError, match="FILE_PATH_INVALID"):
        storage.resolve(file_id, "inputs")


def test_damaged_image(setup_model, tmp_path):
    """文件登记成功不等于图像可解码，损坏内容需明确失败。"""
    storage, _, _, _ = setup_model
    source = tmp_path / "bad.jpg"
    source.write_bytes(b"not an image")
    file_id = storage.register(source, "inputs")
    with pytest.raises(IntegrationError, match="IMAGE_INVALID"):
        storage.read_image(file_id)


def test_failed_artifact_write_has_no_success(setup_model, monkeypatch):
    """磁盘写入失败后清理临时目录并保留原错误语义。"""
    import xunzheng_inference.runner as runner_module

    storage, _, runner, build = setup_model
    _, request = build()

    def fail(*args):
        """注入预期异常，检查失败路径而不更改被测业务条件。"""
        raise OSError("disk full")

    monkeypatch.setattr(runner_module, "atomic_json", fail)
    with pytest.raises(IntegrationError, match="EXECUTION_FAILED"):
        runner.run(request)
    destination = storage.execution_path(request)
    assert not destination.exists()
    assert not list(destination.parent.glob(".pending-*"))


def test_json_logs_rotation_redaction_and_idempotence(tmp_path):
    """重复初始化不增加处理器，日志轮转时仍不泄露秘密。"""
    settings = Settings(root=tmp_path, log_max_bytes=300, log_backups=2)
    logger = configure_logging(settings)
    configure_logging(settings)
    assert len(logger.handlers) == 2
    for index in range(12):
        emit(
            "train_step",
            run_id="safe",
            step=index,
            loss=0.5,
            token="secret",
            device="https://signed.example?token=secret",
        )
    logger.error("secret external message", exc_info=ValueError("secret"))
    for handler in logger.handlers:
        handler.flush()
    files = list((tmp_path / "logs").glob("runtime-*"))
    assert 1 < len(files) <= 3
    lines = []
    for file in files:
        lines.extend(file.read_text(encoding="utf-8").splitlines())
    assert all("secret" not in line for line in lines)
    assert all("event" in json.loads(line) for line in lines)
    for handler in logger.handlers[:]:
        handler.close()
        logger.removeHandler(handler)


def test_package_without_torch():
    """基础模块应支持未安装可选模型运行时的环境。"""
    code = """
import importlib.abc, sys
class BlockTorch(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname == "torch" or fullname.startswith("torch."):
            raise ModuleNotFoundError("blocked for optional dependency test")
sys.meta_path.insert(0, BlockTorch())
from xunzheng_inference.runner import InferenceRunner
from xunzheng_inference.training.steps import train_step
from xunzheng_inference.adapters.pytorch import require_torch
from xunzheng_inference.errors import IntegrationError
assert "torch" not in sys.modules
try:
    require_torch()
except IntegrationError as exc:
    assert exc.code == "TORCH_NOT_INSTALLED"
else:
    raise AssertionError("missing dependency not detected")
"""
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


def test_runtime_events_correlate(setup_model, tmp_path):
    """日志事件必须能按任务和追踪标识关联。"""
    _, _, runner, build = setup_model
    logger = configure_logging(Settings(root=tmp_path))
    _, request = build()
    runner.run(request)
    for handler in logger.handlers:
        handler.flush()
    path = next((tmp_path / "logs").glob("*.jsonl"))
    events = []
    for line in path.read_text(encoding="utf-8").splitlines():
        events.append(json.loads(line))
    assert {e["event"] for e in events} >= {"model_loaded", "execution_finished", "stage_finished"}
    assert all(e["task_id"] == "task" and e["trace_id"] == "trace" for e in events)
    for handler in logger.handlers[:]:
        handler.close()
        logger.removeHandler(handler)
