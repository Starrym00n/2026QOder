"""真实优化器更新、模式恢复与检查点续训测试。"""

import random

import pytest
import torch

from tests.fixtures.networks import TinyTrainingAdapter
from xunzheng_inference.contracts import TrainingConfig
from xunzheng_inference.errors import IntegrationError
from xunzheng_inference.training.checkpoints import (
    restore_checkpoint,
    save_checkpoint,
    seed_training,
)
from xunzheng_inference.training.steps import train_step, validation_step


def setup_training(tmp_path, device):
    """构建独立模型与显式合成批次。"""
    config = TrainingConfig(
        run_id="synthetic", model_id="tiny", model_version="v1", device=device, output_dir=tmp_path
    )
    seed_training(config)
    adapter = TinyTrainingAdapter()
    model = adapter.build_model(config)
    optimizer = torch.optim.Adam(model.parameters(), lr=config.learning_rate)
    batch = (torch.rand(2, 3, 4, 4), torch.zeros(2, 4, 4, dtype=torch.long))
    return config, adapter, model, optimizer, batch


def snapshot(model):
    """复制参数值，用于行为断言。"""
    parameters = []
    for parameter in model.parameters():
        parameters.append(parameter.detach().clone())
    return parameters


def test_train_and_validation(tmp_path, device):
    """训练更新参数，验证保留参数并恢复各模块原模式。"""
    config, adapter, model, optimizer, batch = setup_training(tmp_path, device)
    before = snapshot(model)
    result = train_step(model, optimizer, adapter, batch, config, epoch=0, step=0)
    assert isinstance(result.loss, float) and result.loss > 0
    assert any(not torch.equal(a, b) for a, b in zip(before, model.parameters(), strict=True))
    model.conv.eval()  # 各模块混合使用的训练与评估模式必须逐一恢复。
    modes = [m.training for m in model.modules()]
    before = snapshot(model)
    validation_step(model, adapter, batch, config, epoch=0, step=1)
    assert all(torch.equal(a, b) for a, b in zip(before, model.parameters(), strict=True))
    assert [m.training for m in model.modules()] == modes


def test_checkpoint_exact_continuation(tmp_path, device):
    """恢复参数、优化器和随机状态后，下一步更新应与连续训练一致。"""
    config, adapter, model, optimizer, batch = setup_training(tmp_path, device)
    train_step(model, optimizer, adapter, batch, config, epoch=0, step=0)
    saved = snapshot(model)
    path = save_checkpoint(model, optimizer, config, epoch=0, step=1)
    expected_random = (random.random(), torch.rand(1), torch.rand(1, device=device))
    train_step(model, optimizer, adapter, batch, config, epoch=0, step=1)
    expected = snapshot(model)
    fresh = adapter.build_model(config)
    fresh_optimizer = torch.optim.Adam(fresh.parameters(), lr=config.learning_rate)
    assert restore_checkpoint(fresh, fresh_optimizer, config, path) == (0, 1)
    assert all(torch.equal(a, b) for a, b in zip(saved, fresh.parameters(), strict=True))
    assert random.random() == expected_random[0]
    assert torch.equal(torch.rand(1), expected_random[1])
    assert torch.equal(torch.rand(1, device=device), expected_random[2])
    train_step(fresh, fresh_optimizer, adapter, batch, config, epoch=0, step=1)
    assert all(torch.equal(a, b) for a, b in zip(expected, fresh.parameters(), strict=True))


def test_checkpoint_failures_rollback(tmp_path):
    """检查点损坏或配置不匹配时回滚已有模型状态。"""
    config, adapter, model, optimizer, batch = setup_training(tmp_path, "cpu")
    train_step(model, optimizer, adapter, batch, config, epoch=0, step=0)
    path = save_checkpoint(model, optimizer, config, epoch=1, step=1)
    before = snapshot(model)
    changed = config.model_copy(update={"model_version": "other"})
    with pytest.raises(IntegrationError, match="CHECKPOINT_CONFIG_MISMATCH"):
        restore_checkpoint(model, optimizer, changed, path)
    path.write_bytes(b"corrupted")
    with pytest.raises(IntegrationError, match="CHECKPOINT_RESTORE_FAILED"):
        restore_checkpoint(model, optimizer, config, path)
    assert all(torch.equal(a, b) for a, b in zip(before, model.parameters(), strict=True))


def test_invalid_loss_and_validation_error_restore(tmp_path):
    """非法损失不更新参数，验证异常后恢复训练模式。"""
    config, adapter, model, optimizer, batch = setup_training(tmp_path, "cpu")
    adapter.loss = lambda *args: torch.tensor(float("nan"), requires_grad=True)
    before = snapshot(model)
    with pytest.raises(IntegrationError, match="LOSS_NONFINITE"):
        train_step(model, optimizer, adapter, batch, config, epoch=0, step=0)
    assert all(torch.equal(a, b) for a, b in zip(before, model.parameters(), strict=True))

    def fail(*args):
        """注入预期异常，检查失败路径而不更改被测业务条件。"""
        raise RuntimeError("validation error")

    adapter.validation_loss = fail
    model.train()
    with pytest.raises(RuntimeError):
        validation_step(model, adapter, batch, config, epoch=0, step=0)
    assert model.training


def test_optimizer_ownership_and_checkpoint_model_mismatch(tmp_path):
    """拒绝错误优化器归属和不匹配的模型检查点。"""
    config, adapter, model, optimizer, batch = setup_training(tmp_path, "cpu")
    other = adapter.build_model(config)
    with pytest.raises(IntegrationError, match="OPTIMIZER_MODEL_MISMATCH"):
        train_step(other, optimizer, adapter, batch, config, epoch=0, step=0)
    path = save_checkpoint(model, optimizer, config, epoch=0, step=0)
    different = torch.nn.Conv2d(3, 5, 1)
    different_optimizer = torch.optim.Adam(different.parameters(), lr=config.learning_rate)
    before = snapshot(different)
    with pytest.raises(IntegrationError, match="CHECKPOINT_MODEL_MISMATCH"):
        restore_checkpoint(different, different_optimizer, config, path)
    assert all(torch.equal(a, b) for a, b in zip(before, different.parameters(), strict=True))
