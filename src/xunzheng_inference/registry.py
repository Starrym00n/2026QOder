"""显式注册模型；调用方通过执行器串行访问。"""

from collections.abc import Callable
from time import perf_counter

from .adapters.base import Adapter
from .contracts import Manifest, Request
from .errors import IntegrationError
from .logging_config import emit
from .storage import LocalStorage, digest


class Registry:
    """保存不可变模型清单，并持有仅供推理的适配器实例。"""

    def __init__(self, storage: LocalStorage) -> None:
        """分开保存可信工厂、版本清单与按设备复用的实例。"""
        self.storage = storage
        self._factories: dict[str, Callable[[], Adapter]] = {}
        self._instance_adapters: set[str] = set()
        self._manifests: dict[tuple[str, str], Manifest] = {}
        self._instances: dict[tuple[str, str, str], Adapter] = {}

    def register_adapter(self, adapter_id: str, factory: Callable[[], Adapter]) -> None:
        """显式注册可信 Python 代码，不通过导入字符串加载。"""
        self._register(adapter_id, factory)

    def register_instance_adapter(
        self, adapter_id: str, factory: Callable[[], Adapter]
    ) -> None:
        """注册支持实例分割的适配器，仅其可使用 letterbox 预处理。"""
        self._register(adapter_id, factory)
        self._instance_adapters.add(adapter_id)

    def _register(self, adapter_id: str, factory: Callable[[], Adapter]) -> None:
        """拒绝重复标识，保证同一标识只指向一个可信工厂。"""
        if adapter_id in self._factories:
            raise IntegrationError("ADAPTER_CONFLICT")
        self._factories[adapter_id] = factory

    def register_model(self, manifest: Manifest) -> None:
        """拒绝与已有模型版本冲突的声明。"""
        key = (manifest.model_id, manifest.model_version)
        if key in self._manifests and self._manifests[key] != manifest:
            raise IntegrationError("MODEL_VERSION_CONFLICT")
        self._manifests[key] = manifest.model_copy(deep=True)

    def manifest(self, request: Request) -> Manifest:
        """检查任务能力后返回防御性副本。"""
        manifest = self._manifests.get((request.model_id, request.model_version))
        if manifest is None:
            raise IntegrationError("MODEL_NOT_REGISTERED")
        instance_capable = manifest.adapter_id in self._instance_adapters
        if request.task_type == "instance_segmentation" and not instance_capable:
            raise IntegrationError("TASK_NOT_SUPPORTED")
        if request.task_type != manifest.task_type:
            raise IntegrationError("MODEL_TASK_MISMATCH")
        supported = {"whole_image", "letterbox"} if instance_capable else {"whole_image"}
        if manifest.preprocessing.get("mode") not in supported:
            raise IntegrationError("PREPROCESSING_NOT_SUPPORTED")
        return manifest.model_copy(deep=True)

    def acquire(self, request: Request, manifest: Manifest) -> Adapter:
        """仅复用模型版本和显式指定设备均一致的实例。"""
        device = "cuda:0" if request.device == "cuda" else request.device
        key = (manifest.model_id, manifest.model_version, device)
        metadata = request.model_dump(
            include={
                "trace_id",
                "task_id",
                "attempt_id",
                "generation",
                "model_id",
                "model_version",
            }
        )
        if key in self._instances:
            emit("model_reused", **metadata, device=request.device, reused=True)
            return self._instances[key]
        factory = self._factories.get(manifest.adapter_id)
        if factory is None:
            raise IntegrationError("ADAPTER_NOT_REGISTERED")
        start = perf_counter()
        weights = self.storage.resolve(manifest.weights_file_id, "weights")
        if digest(weights) != manifest.weights_hash:
            raise IntegrationError("WEIGHTS_HASH_MISMATCH")
        adapter = factory()
        try:
            adapter.load(manifest, weights, device)
        except Exception:
            adapter.close()
            raise
        self._instances[key] = adapter
        emit(
            "model_loaded",
            **metadata,
            device=request.device,
            duration_ms=(perf_counter() - start) * 1000,
            reused=False,
        )
        return adapter

    def close(self) -> None:
        """释放全部已加载的推理实例；此处不持有训练模型。"""
        for adapter in self._instances.values():
            adapter.close()
        self._instances.clear()
