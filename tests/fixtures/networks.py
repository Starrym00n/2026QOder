"""使用真实的小型 torch 网络验证机制，不用于病害识别。"""

import torch
from PIL import Image
from torch import nn

from xunzheng_inference.adapters.base import Prediction
from xunzheng_inference.adapters.pytorch import TorchAdapter
from xunzheng_inference.contracts import Detection, Manifest, TrainingConfig


class TinyNetwork(nn.Module):
    """生成双通道 logits，不使用预训练或外部权重。"""

    def __init__(self):
        """使用一个卷积层完成测试需要的真实参数更新。"""
        super().__init__()
        self.conv = nn.Conv2d(3, 2, kernel_size=1)

    def forward(self, inputs):
        """执行真实张量运算，供调用方断言推理语义。"""
        return self.conv(inputs)


def preprocess(image: Image.Image, manifest: Manifest, device):
    """使用明确的测试归一化规则，并保持图像尺寸。"""
    assert manifest.preprocessing["scale"] == "0_1"
    tensor = torch.tensor(list(image.get_flattened_data()), dtype=torch.float32)
    tensor = tensor.reshape(image.height, image.width, 3).permute(2, 0, 1).unsqueeze(0)
    return tensor.to(device) / 255


def decode(output, image: Image.Image, manifest: Manifest):
    """将合成 logits 转换为类别掩膜或一个覆盖全图的合成检测框。"""
    assert not output.requires_grad
    if manifest.task_type == "detection":
        score = float(output.softmax(1)[0, 1].mean().cpu())
        return Prediction(
            detections=[
                Detection(
                    class_id=1,
                    score=score,
                    bbox=(0, 0, image.width, image.height),
                )
            ]
        )
    labels = output.argmax(1).squeeze(0).to("cpu").flatten().tolist()
    mask = Image.new("L", image.size)
    mask.putdata(labels)
    return Prediction(mask=mask)


def make_adapter():
    """每次工厂调用都返回持有新推理模型的适配器。"""
    return TorchAdapter(lambda manifest: TinyNetwork(), preprocess, decode)


class TinyTrainingAdapter:
    """迁移调用方提供的图像与标签元组，并计算交叉熵。"""

    def build_model(self, config: TrainingConfig):
        """构建与推理注册表独立的训练实例。"""
        return TinyNetwork().to(config.device)

    def loss(self, model, batch, device):
        """计算可微分的像素分类损失。"""
        inputs, labels = batch
        # 与 baseline 一致：CUDA 的 nll_loss2d 无确定性实现，先把通道维
        # 移到末位再展平，走确定性 nll_loss 路径，避免测试顺序影响结果。
        logits = model(inputs.to(device))
        flat_logits = logits.movedim(1, -1).reshape(-1, logits.shape[1])
        return nn.functional.cross_entropy(flat_logits, labels.to(device).reshape(-1))

    def validation_loss(self, model, batch, device):
        """计算验证损失，不改变调用方的数据划分。"""
        assert not torch.is_grad_enabled()
        assert not model.training
        return self.loss(model, batch, device)
