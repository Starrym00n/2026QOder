"""仅记录白名单内的 JSON 事件，不序列化异常消息或用户输入。"""

import json
import logging
import math
import os
from datetime import UTC, datetime
from logging.handlers import RotatingFileHandler

from .settings import Settings

FIELDS = frozenset(
    {
        "trace_id",
        "task_id",
        "attempt_id",
        "generation",
        "model_id",
        "model_version",
        "device",
        "stage",
        "duration_ms",
        "error_code",
        "run_id",
        "epoch",
        "step",
        "loss",
        "learning_rate",
        "reused",
    }
)
LOGGER_NAME = "xunzheng"


class JsonFormatter(logging.Formatter):
    """仅序列化已知事件字段和安全的标量值。"""

    def format(self, record: logging.LogRecord) -> str:
        """丢弃任意消息、异常文本和未知字段。"""
        event = getattr(record, "event", "diagnostic")
        if event not in EVENTS:
            event = "diagnostic"
        data = {
            "time": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "event": event,
        }
        for key in FIELDS:
            value = getattr(record, key, None)
            if isinstance(value, float) and not math.isfinite(value):
                continue
            if isinstance(value, (int, float, bool)):
                data[key] = value
            elif isinstance(value, str) and _safe(value):
                data[key] = value
        return json.dumps(data, ensure_ascii=False, allow_nan=False)


EVENTS = frozenset(
    {
        "execution_started",
        "execution_finished",
        "execution_failed",
        "stage_finished",
        "stage_failed",
        "train_step_failed",
        "validation_step_failed",
        "model_loaded",
        "model_reused",
        "train_step",
        "validation_step",
        "checkpoint_saved",
        "checkpoint_restored",
        "training_failed",
        "checkpoint_failed",
    }
)


def _safe(value: str) -> bool:
    """限制字符串长度与字符集，避免将外部文本写入结构化日志。"""
    if len(value) > 100:
        return False
    for character in value:
        if not character.isalnum() and character not in "_-.:":
            return False
    return True


def configure_logging(settings: Settings) -> logging.Logger:
    """仅配置本包日志器；各进程使用独立的轮转日志文件。"""
    logger = logging.getLogger(LOGGER_NAME)
    log_dir = settings.root.resolve() / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    for handler in logger.handlers[:]:
        handler.close()
        logger.removeHandler(handler)
    file_handler = RotatingFileHandler(
        log_dir / f"runtime-{os.getpid()}.jsonl",
        encoding="utf-8",
        maxBytes=settings.log_max_bytes,
        backupCount=settings.log_backups,
    )
    handlers: list[logging.Handler] = [logging.StreamHandler(), file_handler]
    for handler in handlers:
        handler.setFormatter(JsonFormatter())
        logger.addHandler(handler)
    logger.setLevel(settings.log_level)
    logger.propagate = False
    return logger


def emit(event: str, **fields: object) -> None:
    """仅使用白名单元数据记录预定义事件。"""
    if event.endswith("failed"):
        level = logging.ERROR
    else:
        level = logging.INFO
    logging.getLogger(LOGGER_NAME).log(level, "", extra={"event": event, **fields})
