"""测试用推理桩：不导入 onnxruntime，也不加载真实权重。"""

from typing import Any


class StubInference:
    """满足启动生命周期与关闭契约；推理调用视为测试错误。"""

    def __init__(self) -> None:
        """记录生命周期状态，便于断言启动时已预热。"""
        self.warmed = False
        self.closed = False

    def warmup(self) -> None:
        """模拟启动时创建会话。"""
        self.warmed = True

    def infer(self, image: Any, conf: float, device: str) -> Any:
        """真实推理不应在仅测试授权/路由的用例中发生。"""
        raise AssertionError("StubInference.infer 不应被调用")

    def close(self) -> None:
        """模拟释放会话。"""
        self.closed = True