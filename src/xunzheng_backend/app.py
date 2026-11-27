"""提供 FastAPI 应用工厂，操作员认证未配置时拒绝受保护请求。"""

import os
import secrets
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from time import perf_counter
from typing import Annotated, Any
from uuid import uuid4

from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException as StarletteHTTPException

from xunzheng_inference.errors import IntegrationError
from xunzheng_inference.gadaseg import DEFAULT_CONF, MIN_DISPLAY_CONF
from xunzheng_inference.logging_config import configure_logging, emit
from xunzheng_inference.settings import Settings

from .inference import (
    ALLOWED_CONTENT_TYPES,
    InferenceResponse,
    InferenceWorker,
    decode_upload,
    media_type,
    read_image_body,
)
from .training import TrainingPlan, TrainingRequest, TrainingService

PROJECT_ROOT = Path(__file__).resolve().parents[2]
MODEL_PATH_ENV = "XUNZHENG_MODEL_PATH"


def resolve_model_path() -> Path:
    """解析默认模型路径：相对路径一律基于仓库根目录，不依赖启动目录。"""
    configured = os.environ.get(MODEL_PATH_ENV)
    candidate = Path(configured).expanduser() if configured else Path(
        "models/gadaseg-t10-r800.onnx"
    )
    return candidate if candidate.is_absolute() else PROJECT_ROOT / candidate


def create_app(
    service: TrainingService | None = None,
    token: str | None = None,
    projects: frozenset[str] | None = None,
    inference: InferenceWorker | None = None,
) -> FastAPI:
    """创建 API 应用；启动时尝试预热默认 CPU 会话，失败只记录并继续。"""
    service = service or TrainingService(Path("var/training"))
    if token is None:
        token = os.environ.get("XUNZHENG_API_TOKEN")
    if projects is None:
        configured_projects = os.environ.get("XUNZHENG_PROJECTS", "").split(",")
        projects = frozenset(filter(None, map(str.strip, configured_projects)))
    inference = inference or InferenceWorker(
        PROJECT_ROOT / "var/inference", resolve_model_path()
    )
    app = FastAPI(title="桥智巡后端基础接口", version="0.1.0", lifespan=lifespan)
    app.state.training = service
    app.state.token = token
    app.state.projects = projects
    app.state.inference = inference
    app.state.inference_warmup_error = None
    install_errors(app)
    app.include_router(router)
    return app


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """初始化日志并尝试预热推理；失败记录稳定错误码但阻止不了其他接口。"""
    logger = configure_logging(Settings(root=app.state.training.root.parent))
    handlers = logger.handlers[:]
    try:
        error_code: str | None = None
        try:
            app.state.inference.warmup()
        except IntegrationError as exc:
            error_code = exc.code
        except Exception:
            error_code = "INFERENCE_WARMUP_FAILED"
        app.state.inference_warmup_error = error_code
        if error_code is not None:
            emit(
                "stage_failed",
                trace_id=uuid4().hex,
                stage="inference_warmup",
                error_code=error_code,
            )
        yield
    finally:
        app.state.inference.close()
        for handler in handlers:
            handler.close()
            if handler in logger.handlers:
                logger.removeHandler(handler)


def authorize(request: Request, authorization: Annotated[str | None, Header()] = None) -> None:
    """校验操作员令牌；未配置凭证时禁用受保护接口。"""
    token = request.app.state.token
    if not token:
        raise HTTPException(503, "AUTH_NOT_CONFIGURED")
    supplied = authorization or ""
    if not secrets.compare_digest(supplied.encode(), f"Bearer {token}".encode()):
        raise HTTPException(401, "UNAUTHORIZED", headers={"WWW-Authenticate": "Bearer"})


def project_service(
    project_id: str, request: Request, _: Annotated[None, Depends(authorize)]
) -> TrainingService:
    """解析模型或数据集标识前，先校验项目访问范围。"""
    if project_id not in request.app.state.projects:
        raise HTTPException(403, "PROJECT_FORBIDDEN")
    return request.app.state.training


ServiceDep = Annotated[TrainingService, Depends(project_service)]


def project_inference(
    project_id: str, request: Request, _: Annotated[None, Depends(authorize)]
) -> InferenceWorker:
    """推理接口复用同一令牌与项目白名单，不接受任意模型路径。"""
    if project_id not in request.app.state.projects:
        raise HTTPException(403, "PROJECT_FORBIDDEN")
    return request.app.state.inference


InferenceDep = Annotated[InferenceWorker, Depends(project_inference)]
router = APIRouter(prefix="/api/v1")


@router.get("/health")
def health() -> dict[str, str]:
    """报告进程存活状态，不代表未配置的云服务已经就绪。"""
    return {"status": "ok", "stage": "foundation", "training_dispatch": "not_configured"}


@router.get("/projects/{project_id}/training-recipes")
def recipes(project_id: str, service: ServiceDep) -> list[dict[str, str]]:
    """仅列出当前项目获授权的配方，不暴露内部路径。"""
    available_recipes = []
    for recipe in service.recipes.values():
        if project_id not in recipe.projects:
            continue
        available_recipes.append(
            {
                "recipe_id": recipe.recipe_id,
                "model_id": recipe.model_id,
                "model_version": recipe.model_version,
            }
        )
    return available_recipes


@router.post("/projects/{project_id}/training-plans/validate")
def validate_training(project_id: str, body: TrainingRequest, service: ServiceDep) -> TrainingPlan:
    """校验待交接的训练计划，不表示训练任务已入队。"""
    return service.plan(project_id, body)


@router.post("/projects/{project_id}/inference", response_model=InferenceResponse)
async def infer_image(
    project_id: str,
    request: Request,
    worker: InferenceDep,
    conf: Annotated[float, Query(ge=MIN_DISPLAY_CONF, le=1.0)] = DEFAULT_CONF,
    device: Annotated[str, Query(pattern=r"^(cpu|cuda(:[0-9]+)?)$")] = "cpu",
) -> InferenceResponse:
    """对单张 JPEG/PNG 同步推理，返回原图坐标的实例框与裁剪掩膜。"""
    if media_type(request.headers.get("content-type")) not in ALLOWED_CONTENT_TYPES:
        raise HTTPException(415, "IMAGE_TYPE_UNSUPPORTED")
    data = await read_image_body(request)
    image = decode_upload(data)
    return await run_in_threadpool(worker.infer, image, conf, device)


def install_errors(app: FastAPI) -> None:
    """注册安全的校验与业务错误处理，并由服务端生成请求标识。"""

    @app.middleware("http")
    async def trace(request: Request, call_next: Any) -> Any:
        """追踪响应，不记录请求体、URL 或认证头。"""
        request.state.request_id = uuid4().hex
        started = perf_counter()
        try:
            response = await call_next(request)
        except Exception as exc:
            emit(
                "stage_failed",
                trace_id=request.state.request_id,
                stage="http",
                error_code=type(exc).__name__,
            )
            response = JSONResponse(
                status_code=500,
                content={"error_code": "INTERNAL_ERROR", "request_id": request.state.request_id},
            )
        response.headers["X-Request-ID"] = request.state.request_id
        emit(
            "stage_finished",
            trace_id=request.state.request_id,
            stage="http",
            error_code=f"HTTP_{response.status_code}",
            duration_ms=(perf_counter() - started) * 1000,
        )
        return response

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        """保留鉴权响应头，并使用统一错误体。"""
        return JSONResponse(
            status_code=exc.status_code,
            headers=exc.headers,
            content={
                "error_code": exc.detail if isinstance(exc, HTTPException)
                else {404: "ROUTE_NOT_FOUND", 405: "METHOD_NOT_ALLOWED"}.get(
                    exc.status_code, f"HTTP_{exc.status_code}"
                ),
                "request_id": request.state.request_id,
            },
        )

    @app.exception_handler(IntegrationError)
    async def domain_error(request: Request, exc: IntegrationError) -> JSONResponse:
        """使用稳定业务错误码隐藏内部异常详情。"""
        return JSONResponse(
            status_code={
                "RECIPE_NOT_FOUND": 404,
                "DATASET_NOT_FOUND": 404,
                "RECIPE_VERSION_CHANGED": 409,
                "IMAGE_TYPE_UNSUPPORTED": 415,
                "IMAGE_TOO_LARGE": 413,
                "IMAGE_PIXELS_EXCEEDED": 413,
                "IMAGE_INVALID": 422,
                "DEVICE_INVALID": 422,
                "INFERENCE_PARAMETER_INVALID": 422,
                "MODEL_UNAVAILABLE": 503,
                "MODEL_NOT_READY": 503,
                "MODEL_SHAPE_INVALID": 503,
                "MODEL_LOAD_FAILED": 503,
                "DEVICE_UNAVAILABLE": 503,
                "ONNXRUNTIME_NOT_INSTALLED": 503,
                "NUMPY_NOT_INSTALLED": 503,
                "OPENCV_NOT_INSTALLED": 503,
                "WEIGHTS_HASH_MISMATCH": 503,
            }.get(exc.code, 500),
            content={"error_code": exc.code, "request_id": request.state.request_id},
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        """校验错误不回显提交的秘密或非法请求内容。"""
        return JSONResponse(
            status_code=422,
            content={"error_code": "REQUEST_INVALID", "request_id": request.state.request_id},
        )
