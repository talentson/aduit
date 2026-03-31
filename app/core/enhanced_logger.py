#!/usr/bin/env python3
"""
Enhanced logging system for comprehensive operation tracking
Specifically designed for AI learning and training operations
"""

import inspect
import json
import logging
import sys
import threading
import time
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional


class LogLevel(Enum):
    """Log severity levels"""

    DEBUG = 10
    INFO = 20
    WARNING = 30
    ERROR = 40
    CRITICAL = 50


class OperationType(Enum):
    """Types of operations that can be logged"""

    # AI Learning Operations
    AI_TRAINING_START = "ai_training_start"
    AI_TRAINING_COMPLETE = "ai_training_complete"
    AI_TRAINING_FAILED = "ai_training_failed"
    AI_MODEL_SAVE = "ai_model_save"
    AI_MODEL_LOAD = "ai_model_load"

    # Document Processing
    DOCUMENT_UPLOAD = "document_upload"
    DOCUMENT_PARSING = "document_parsing"
    DOCUMENT_PROCESSING_COMPLETE = "document_processing_complete"

    # System Operations
    SYSTEM_STARTUP = "system_startup"
    SYSTEM_SHUTDOWN = "system_shutdown"
    DATABASE_MIGRATION = "database_migration"
    CONFIG_CHANGE = "config_change"

    # User Operations
    USER_LOGIN = "user_login"
    USER_LOGOUT = "user_logout"
    USER_ACTION = "user_action"


@dataclass
class LogEntry:
    """Log entry data structure"""

    timestamp: str
    level: str
    operation: str
    component: str
    module: str
    function: str
    message: str
    user_id: Optional[str] = None
    session_id: Optional[str] = None
    request_id: Optional[str] = None
    duration_ms: Optional[float] = None
    success: Optional[bool] = None
    data: Dict[str, Any] = field(default_factory=dict)
    error_details: Optional[Dict[str, Any]] = None
    stack_trace: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for JSON serialization"""
        result = asdict(self)
        # Handle enums
        if "level" in result:
            result["level"] = (
                result["level"].value if isinstance(result["level"], LogLevel) else result["level"]
            )
        if "operation" in result:
            result["operation"] = (
                result["operation"].value
                if isinstance(result["operation"], OperationType)
                else result["operation"]
            )
        return result


class EnhancedLogger:
    """Enhanced logging system with structured logging and performance tracking"""

    def __init__(
        self,
        app_name: str = "audit_system",
        log_dir: str = "app/data/logs",
        enable_performance_tracking: bool = True,
        enable_metrics_collection: bool = True,
    ):
        self.app_name = app_name
        self.log_dir = Path(log_dir)
        self.log_dir.mkdir(parents=True, exist_ok=True)

        self.enable_performance_tracking = enable_performance_tracking
        self.enable_metrics_collection = enable_metrics_collection

        # Initialize loggers
        self._setup_console_logger()
        self._setup_file_loggers()

        # Performance tracking
        self._performance_data = {}
        self._lock = threading.Lock()

        # Metric storage
        self._metrics = {"operation_counts": {}, "error_counts": {}, "performance_metrics": {}}

    def _setup_console_logger(self):
        """Setup console logging"""
        self.console_logger = logging.getLogger(f"{self.app_name}.console")
        self.console_logger.setLevel(logging.INFO)

        if not self.console_logger.handlers:
            console_handler = logging.StreamHandler(sys.stdout)
            console_handler.setLevel(logging.INFO)

            formatter = logging.Formatter(
                "%(asctime)s - %(name)s - %(levelname)s - %(message)s", datefmt="%Y-%m-%d %H:%M:%S"
            )
            console_handler.setFormatter(formatter)
            self.console_logger.addHandler(console_handler)

    def _setup_file_loggers(self):
        """Setup structured file loggers"""
        # Main structured log
        self.structured_logger = logging.getLogger(f"{self.app_name}.structured")
        self.structured_logger.setLevel(logging.INFO)

        if not self.structured_logger.handlers:
            log_file = self.log_dir / f"structured_{datetime.now().strftime('%Y%m')}.jsonl"
            file_handler = logging.FileHandler(log_file, encoding="utf-8")
            file_handler.setLevel(logging.INFO)

            class JsonFormatter(logging.Formatter):
                def format(self, record: logging.LogRecord) -> str:
                    log_dict = {
                        "timestamp": datetime.fromtimestamp(record.created).isoformat(),
                        "level": record.levelname,
                        "name": record.name,
                        "message": record.getMessage(),
                        "module": record.module,
                        "function": record.funcName,
                        "line": record.lineno,
                    }

                    # Add extra fields if present
                    if hasattr(record, "extra_data"):
                        log_dict.update(record.extra_data)

                    return json.dumps(log_dict, ensure_ascii=False)

            file_handler.setFormatter(JsonFormatter())
            self.structured_logger.addHandler(file_handler)

        # Error log
        self.error_logger = logging.getLogger(f"{self.app_name}.error")
        self.error_logger.setLevel(logging.ERROR)

        if not self.error_logger.handlers:
            error_file = self.log_dir / f"errors_{datetime.now().strftime('%Y%m%d')}.log"
            error_handler = logging.FileHandler(error_file, encoding="utf-8")
            error_handler.setLevel(logging.ERROR)

            error_formatter = logging.Formatter(
                "[%(asctime)s] [%(levelname)s] %(name)s: %(message)s\n"
                "Module: %(module)s, Function: %(funcName)s, Line: %(lineno)d\n",
                datefmt="%Y-%m-%d %H:%M:%S",
            )
            error_handler.setFormatter(error_formatter)
            self.error_logger.addHandler(error_handler)

    def _get_caller_info(self, skip_frames: int = 2) -> Dict[str, str]:
        """Get information about the calling function"""
        frame = inspect.currentframe()
        for _ in range(skip_frames):
            frame = frame.f_back if frame else None

        if not frame:
            return {"module": "unknown", "function": "unknown"}

        module = inspect.getmodule(frame).__name__ if inspect.getmodule(frame) else "unknown"
        function = frame.f_code.co_name

        return {"module": module, "function": function}

    def log_operation(
        self,
        operation: OperationType,
        component: str,
        message: str,
        level: LogLevel = LogLevel.INFO,
        user_id: Optional[str] = None,
        session_id: Optional[str] = None,
        request_id: Optional[str] = None,
        success: Optional[bool] = None,
        data: Optional[Dict[str, Any]] = None,
        error_details: Optional[Dict[str, Any]] = None,
        duration_ms: Optional[float] = None,
        include_stack_trace: bool = False,
    ):
        """Log a structured operation"""
        caller_info = self._get_caller_info()

        log_entry = LogEntry(
            timestamp=datetime.now().isoformat(),
            level=level,
            operation=operation,
            component=component,
            module=caller_info["module"],
            function=caller_info["function"],
            message=message,
            user_id=user_id,
            session_id=session_id,
            request_id=request_id,
            duration_ms=duration_ms,
            success=success,
            data=data or {},
            error_details=error_details,
            stack_trace=None,
        )

        if include_stack_trace:
            import traceback

            log_entry.stack_trace = traceback.format_stack()

        # Log to appropriate channel
        self._write_structured_log(log_entry)

        # Update metrics
        if self.enable_metrics_collection:
            self._update_metrics(log_entry)

        # Also log to console for immediate visibility
        console_message = f"[{operation.value}] {message}"
        if user_id:
            console_message += f" (User: {user_id})"
        if duration_ms:
            console_message += f" [Duration: {duration_ms:.2f}ms]"

        if level == LogLevel.ERROR or level == LogLevel.CRITICAL:
            self.console_logger.error(console_message)
            if error_details:
                self.error_logger.error(f"{message} - Details: {error_details}")
        elif level == LogLevel.WARNING:
            self.console_logger.warning(console_message)
        elif level == LogLevel.INFO:
            self.console_logger.info(console_message)
        else:
            self.console_logger.debug(console_message)

    def _write_structured_log(self, entry: LogEntry):
        """Write structured log entry to JSONL file"""
        try:
            # Use the structured logger with extra data
            logger = logging.getLogger(f"{self.app_name}.structured")

            # Create a log record with extra data
            extra_data = entry.to_dict()

            # Remove None values for cleaner JSON
            extra_data = {k: v for k, v in extra_data.items() if v is not None}

            # Log at appropriate level
            if entry.level == LogLevel.ERROR or entry.level == LogLevel.CRITICAL:
                logger.error(entry.message, extra={"extra_data": extra_data})
            elif entry.level == LogLevel.WARNING:
                logger.warning(entry.message, extra={"extra_data": extra_data})
            elif entry.level == LogLevel.INFO:
                logger.info(entry.message, extra={"extra_data": extra_data})
            else:
                logger.debug(entry.message, extra={"extra_data": extra_data})

        except Exception as e:
            self.console_logger.error(f"Failed to write structured log: {e}")

    def _update_metrics(self, entry: LogEntry):
        """Update internal metrics based on log entry"""
        with self._lock:
            # Count operations
            op_key = (
                entry.operation.value
                if isinstance(entry.operation, OperationType)
                else entry.operation
            )
            self._metrics["operation_counts"][op_key] = (
                self._metrics["operation_counts"].get(op_key, 0) + 1
            )

            # Count errors
            if entry.level == LogLevel.ERROR or entry.level == LogLevel.CRITICAL:
                self._metrics["error_counts"][op_key] = (
                    self._metrics["error_counts"].get(op_key, 0) + 1
                )

            # Track performance if duration is available
            if entry.duration_ms is not None:
                if op_key not in self._metrics["performance_metrics"]:
                    self._metrics["performance_metrics"][op_key] = {
                        "count": 0,
                        "total_duration": 0.0,
                        "min_duration": float("inf"),
                        "max_duration": 0.0,
                    }

                perf = self._metrics["performance_metrics"][op_key]
                perf["count"] += 1
                perf["total_duration"] += entry.duration_ms
                perf["min_duration"] = min(perf["min_duration"], entry.duration_ms)
                perf["max_duration"] = max(perf["max_duration"], entry.duration_ms)

    @contextmanager
    def track_performance(
        self,
        operation: OperationType,
        component: str,
        message: str = None,
        user_id: Optional[str] = None,
        session_id: Optional[str] = None,
        request_id: Optional[str] = None,
    ):
        """
        Context manager for tracking operation performance

        Usage:
            with logger.track_performance(OperationType.AI_TRAINING, 'AI Learning', '模型训练'):
                # Your operation here
                train_model()
        """
        if not self.enable_performance_tracking:
            yield
            return

        start_time = time.time()
        operation_key = f"{component}_{operation.value}_{start_time}"

        try:
            # Log start of operation
            self.log_operation(
                operation=operation,
                component=component,
                message=f"开始: {message or operation.value}",
                level=LogLevel.INFO,
                user_id=user_id,
                session_id=session_id,
                request_id=request_id,
            )

            yield

            # Log successful completion
            duration_ms = (time.time() - start_time) * 1000
            self.log_operation(
                operation=operation,
                component=component,
                message=f"完成: {message or operation.value}",
                level=LogLevel.INFO,
                user_id=user_id,
                session_id=session_id,
                request_id=request_id,
                success=True,
                duration_ms=duration_ms,
            )

        except Exception as e:
            # Log failure
            duration_ms = (time.time() - start_time) * 1000
            self.log_operation(
                operation=(
                    OperationType.AI_TRAINING_FAILED
                    if operation == OperationType.AI_TRAINING_START
                    else operation
                ),
                component=component,
                message=f"失败: {message or operation.value} - {str(e)}",
                level=LogLevel.ERROR,
                user_id=user_id,
                session_id=session_id,
                request_id=request_id,
                success=False,
                duration_ms=duration_ms,
                error_details={"error": str(e), "type": type(e).__name__},
                include_stack_trace=True,
            )
            raise

    def log_ai_training_start(
        self,
        model_type: str,
        documents_count: int,
        user_id: Optional[str] = None,
        session_id: Optional[str] = None,
        additional_data: Optional[Dict[str, Any]] = None,
    ):
        """Log AI training start"""
        data = {"model_type": model_type, "documents_count": documents_count}
        if additional_data:
            data.update(additional_data)

        self.log_operation(
            operation=OperationType.AI_TRAINING_START,
            component="AI Learning",
            message=f"开始{model_type}模型训练，文档数: {documents_count}",
            level=LogLevel.INFO,
            user_id=user_id,
            session_id=session_id,
            data=data,
        )

    def log_ai_training_complete(
        self,
        model_type: str,
        model_version: str,
        training_samples: int,
        model_files: List[str],
        duration_ms: float,
        user_id: Optional[str] = None,
        session_id: Optional[str] = None,
    ):
        """Log AI training completion"""
        self.log_operation(
            operation=OperationType.AI_TRAINING_COMPLETE,
            component="AI Learning",
            message=f"完成{model_type}模型训练，版本: {model_version}",
            level=LogLevel.INFO,
            user_id=user_id,
            session_id=session_id,
            success=True,
            duration_ms=duration_ms,
            data={
                "model_type": model_type,
                "model_version": model_version,
                "training_samples": training_samples,
                "model_files": model_files,
                "duration_seconds": duration_ms / 1000,
            },
        )

    def log_ai_training_failed(
        self,
        model_type: str,
        error: str,
        error_type: str,
        duration_ms: float,
        user_id: Optional[str] = None,
        session_id: Optional[str] = None,
    ):
        """Log AI training failure"""
        self.log_operation(
            operation=OperationType.AI_TRAINING_FAILED,
            component="AI Learning",
            message=f"{model_type}模型训练失败: {error}",
            level=LogLevel.ERROR,
            user_id=user_id,
            session_id=session_id,
            success=False,
            duration_ms=duration_ms,
            error_details={"error": error, "error_type": error_type},
        )

    def get_metrics(self) -> Dict[str, Any]:
        """Get collected metrics"""
        with self._lock:
            # Calculate averages
            for op_key, perf in self._metrics["performance_metrics"].items():
                if perf["count"] > 0:
                    perf["avg_duration"] = perf["total_duration"] / perf["count"]
                else:
                    perf["avg_duration"] = 0
                perf.pop("total_duration", None)

            return {
                "timestamp": datetime.now().isoformat(),
                "operation_counts": dict(self._metrics["operation_counts"]),
                "error_counts": dict(self._metrics["error_counts"]),
                "performance_metrics": self._metrics["performance_metrics"],
                "summary": {
                    "total_operations": sum(self._metrics["operation_counts"].values()),
                    "total_errors": sum(self._metrics["error_counts"].values()),
                    "error_rate": sum(self._metrics["error_counts"].values())
                    / max(sum(self._metrics["operation_counts"].values()), 1),
                },
            }

    def get_recent_logs(
        self,
        limit: int = 100,
        operation: Optional[OperationType] = None,
        component: Optional[str] = None,
        min_level: Optional[LogLevel] = None,
    ) -> List[Dict[str, Any]]:
        """Get recent log entries with filtering"""
        try:
            log_file = self.log_dir / f"structured_{datetime.now().strftime('%Y%m')}.jsonl"
            if not log_file.exists():
                return []

            logs = []
            with open(log_file, "r", encoding="utf-8") as f:
                for line in f:
                    try:
                        log_entry = json.loads(line.strip())

                        # Apply filters
                        if operation and log_entry.get("operation") != operation.value:
                            continue
                        if component and log_entry.get("component") != component:
                            continue
                        if min_level:
                            entry_level = log_entry.get("level")
                            if LogLevel[entry_level].value < min_level.value:
                                continue

                        logs.append(log_entry)
                    except json.JSONDecodeError:
                        continue

            # Return most recent first
            logs.reverse()
            return logs[:limit]

        except Exception as e:
            self.console_logger.error(f"Failed to get recent logs: {e}")
            return []

    def clear_metrics(self):
        """Clear collected metrics"""
        with self._lock:
            self._metrics = {"operation_counts": {}, "error_counts": {}, "performance_metrics": {}}


# Global logger instance
enhanced_logger = EnhancedLogger(
    app_name="audit_system_ai",
    log_dir="app/data/enhanced_logs",
    enable_performance_tracking=True,
    enable_metrics_collection=True,
)


# Convenience functions for common logging operations
def log_ai_training_operation(func: Callable) -> Callable:
    """Decorator for logging AI training operations"""

    def wrapper(*args, **kwargs):
        import inspect

        # Extract function info
        func_name = func.__name__
        module_name = func.__module__

        with enhanced_logger.track_performance(
            operation=OperationType.AI_TRAINING_START,
            component="AI Learning",
            message=f"执行 {module_name}.{func_name}",
        ):
            return func(*args, **kwargs)

    return wrapper


def log_document_processing(func: Callable) -> Callable:
    """Decorator for logging document processing operations"""

    def wrapper(*args, **kwargs):
        import inspect

        # Extract function info
        func_name = func.__name__
        module_name = func.__module__

        with enhanced_logger.track_performance(
            operation=OperationType.DOCUMENT_PROCESSING_COMPLETE,
            component="Document Processing",
            message=f"执行 {module_name}.{func_name}",
        ):
            return func(*args, **kwargs)

    return wrapper


# Example usage
if __name__ == "__main__":
    # Initialize logger
    logger = EnhancedLogger()

    # Simple logging
    logger.log_ai_training_start("logistic_regression", 10, user_id="user123")

    # Performance tracking with context manager
    with logger.track_performance(
        OperationType.AI_TRAINING_START, "AI Learning", "测试训练", user_id="user123"
    ):
        import time

        time.sleep(0.1)  # Simulate work

    # Log completion
    logger.log_ai_training_complete(
        "logistic_regression",
        "v1.0.0",
        10,
        ["model.pkl", "vectorizer.pkl"],
        1500,
        user_id="user123",
    )

    # Get metrics
    metrics = logger.get_metrics()
    print(f"Total operations: {metrics['summary']['total_operations']}")
    print(f"Error rate: {metrics['summary']['error_rate']:.2%}")

    # Get recent logs
    recent_logs = logger.get_recent_logs(limit=5)
    for log in recent_logs:
        print(f"[{log['timestamp']}] {log['operation']}: {log['message']}")
