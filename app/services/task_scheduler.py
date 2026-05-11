"""
分布式任务调度系统
基于Redis实现异步任务队列，支持分布式部署和任务调度
"""

import json
import uuid
import asyncio
from enum import Enum
from typing import Any, Callable, Dict, List, Optional
from dataclasses import dataclass, field
from datetime import datetime
from app.core.logger import logger


class TaskStatus(str, Enum):
    """任务状态"""
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class TaskPriority(int, Enum):
    """任务优先级"""
    LOW = 0
    NORMAL = 5
    HIGH = 10
    CRITICAL = 20


@dataclass
class Task:
    """任务定义"""
    task_id: str
    task_name: str
    task_type: str
    payload: Dict[str, Any]
    status: TaskStatus = TaskStatus.PENDING
    priority: TaskPriority = TaskPriority.NORMAL
    result: Optional[Any] = None
    error: Optional[str] = None
    created_at: str = field(default_factory=lambda: datetime.utcnow().isoformat())
    started_at: Optional[str] = None
    completed_at: Optional[str] = None
    retry_count: int = 0
    max_retries: int = 3
    timeout: int = 300


@dataclass
class TaskResult:
    """任务结果"""
    task_id: str
    status: TaskStatus
    result: Optional[Any] = None
    error: Optional[str] = None
    execution_time: float = 0.0


class RedisTaskQueue:
    """基于Redis的任务队列"""

    def __init__(
        self,
        redis_url: str = "redis://localhost:6379/0",
        queue_name: str = "audit_tasks"
    ):
        self.redis_url = redis_url
        self.queue_name = queue_name
        self._redis = None
        self._processing_queue = f"{queue_name}:processing"
        self._result_prefix = f"{queue_name}:results"
        self._lock = asyncio.Lock()

    async def _get_redis(self):
        """获取Redis连接"""
        if self._redis is None:
            import redis.asyncio as redis
            self._redis = redis.from_url(self.redis_url, decode_responses=True)
        return self._redis

    async def enqueue(
        self,
        task_name: str,
        task_type: str,
        payload: Dict[str, Any],
        priority: TaskPriority = TaskPriority.NORMAL,
        max_retries: int = 3,
        timeout: int = 300
    ) -> str:
        """入队任务"""
        redis = await self._get_redis()

        task_id = str(uuid.uuid4())
        task = Task(
            task_id=task_id,
            task_name=task_name,
            task_type=task_type,
            payload=payload,
            priority=priority,
            max_retries=max_retries,
            timeout=timeout
        )

        task_key = f"{self._result_prefix}:{task_id}"
        task_data = json.dumps({
            "task_id": task.task_id,
            "task_name": task.task_name,
            "task_type": task.task_type,
            "payload": task.payload,
            "status": task.status.value,
            "priority": task.priority.value,
            "created_at": task.created_at,
            "max_retries": task.max_retries,
            "timeout": task.timeout
        })

        pipe = redis.pipeline()
        pipe.hset(task_key, mapping={
            "data": task_data,
            "status": task.status.value
        })
        pipe.expire(task_key, 86400)

        score = -task.priority.value
        pipe.zadd(self.queue_name, {task_id: score})

        await pipe.execute()

        logger.info(f"Task enqueued: {task_id} ({task_name})")
        return task_id

    async def dequeue(self, timeout: int = 5) -> Optional[Task]:
        """出队任务"""
        redis = await self._get_redis()

        result = await redis.zpopmin(self.queue_name, 1)
        if not result:
            await asyncio.sleep(timeout)
            result = await redis.zpopmin(self.queue_name, 1)

        if not result:
            return None

        task_id = result[0][0]
        task_key = f"{self._result_prefix}:{task_id}"

        task_data = await redis.hget(task_key, "data")
        if not task_data:
            return None

        task_dict = json.loads(task_data)
        task = Task(
            task_id=task_dict["task_id"],
            task_name=task_dict["task_name"],
            task_type=task_dict["task_type"],
            payload=task_dict["payload"],
            status=TaskStatus(task_dict["status"]),
            priority=TaskPriority(task_dict["priority"]),
            created_at=task_dict["created_at"],
            max_retries=task_dict.get("max_retries", 3),
            timeout=task_dict.get("timeout", 300)
        )

        await redis.zadd(self._processing_queue, {task_id: asyncio.get_event_loop().time()})

        logger.debug(f"Task dequeued: {task_id} ({task.task_name})")
        return task

    async def complete(self, task_id: str, result: Any):
        """标记任务完成"""
        redis = await self._get_redis()

        task_key = f"{self._result_prefix}:{task_id}"
        task_data = await redis.hget(task_key, "data")

        if task_data:
            task_dict = json.loads(task_data)
            task_dict["status"] = TaskStatus.COMPLETED.value
            task_dict["result"] = result
            task_dict["completed_at"] = datetime.utcnow().isoformat()

            await redis.hset(task_key, mapping={
                "data": json.dumps(task_dict),
                "status": TaskStatus.COMPLETED.value
            })

        await redis.zrem(self._processing_queue, task_id)
        logger.info(f"Task completed: {task_id}")

    async def fail(self, task_id: str, error: str, retry: bool = False):
        """标记任务失败"""
        redis = await self._get_redis()

        task_key = f"{self._result_prefix}:{task_id}"
        task_data = await redis.hget(task_key, "data")

        if task_data:
            task_dict = json.loads(task_data)
            retry_count = task_dict.get("retry_count", 0)

            if retry and retry_count < task_dict.get("max_retries", 3):
                task_dict["retry_count"] = retry_count + 1
                task_dict["status"] = TaskStatus.PENDING.value
                await redis.hset(task_key, mapping={
                    "data": json.dumps(task_dict),
                    "status": TaskStatus.PENDING.value
                })

                score = -TaskPriority.NORMAL.value
                await redis.zadd(self.queue_name, {task_id: score})
                logger.warning(f"Task retry: {task_id} (attempt {retry_count + 1})")
            else:
                task_dict["status"] = TaskStatus.FAILED.value
                task_dict["error"] = error
                task_dict["completed_at"] = datetime.utcnow().isoformat()

                await redis.hset(task_key, mapping={
                    "data": json.dumps(task_dict),
                    "status": TaskStatus.FAILED.value
                })
                logger.error(f"Task failed: {task_id} - {error}")

        await redis.zrem(self._processing_queue, task_id)

    async def get_status(self, task_id: str) -> Optional[TaskStatus]:
        """获取任务状态"""
        redis = await self._get_redis()

        task_key = f"{self._result_prefix}:{task_id}"
        status = await redis.hget(task_key, "status")

        if status:
            return TaskStatus(status)
        return None

    async def get_result(self, task_id: str) -> Optional[TaskResult]:
        """获取任务结果"""
        redis = await self._get_redis()

        task_key = f"{self._result_prefix}:{task_id}"
        task_data = await redis.hget(task_key, "data")

        if not task_data:
            return None

        task_dict = json.loads(task_data)

        created_at = datetime.fromisoformat(task_dict["created_at"])
        completed_at = None
        if task_dict.get("completed_at"):
            completed_at = datetime.fromisoformat(task_dict["completed_at"])

        execution_time = 0.0
        if completed_at and task_dict.get("started_at"):
            started_at = datetime.fromisoformat(task_dict["started_at"])
            execution_time = (completed_at - started_at).total_seconds()

        return TaskResult(
            task_id=task_id,
            status=TaskStatus(task_dict["status"]),
            result=task_dict.get("result"),
            error=task_dict.get("error"),
            execution_time=execution_time
        )

    async def cancel(self, task_id: str) -> bool:
        """取消任务"""
        redis = await self._get_redis()

        task_key = f"{self._result_prefix}:{task_id}"
        task_data = await redis.hget(task_key, "data")

        if task_data:
            task_dict = json.loads(task_data)
            if task_dict["status"] in [TaskStatus.PENDING.value, TaskStatus.RUNNING.value]:
                task_dict["status"] = TaskStatus.CANCELLED.value
                task_dict["completed_at"] = datetime.utcnow().isoformat()

                await redis.hset(task_key, mapping={
                    "data": json.dumps(task_dict),
                    "status": TaskStatus.CANCELLED.value
                })

                await redis.zrem(self.queue_name, task_id)
                await redis.zrem(self._processing_queue, task_id)

                logger.info(f"Task cancelled: {task_id}")
                return True

        return False

    async def get_queue_size(self) -> int:
        """获取队列大小"""
        redis = await self._get_redis()
        return await redis.zcard(self.queue_name)

    async def get_processing_count(self) -> int:
        """获取处理中任务数"""
        redis = await self._get_redis()
        return await redis.zcard(self._processing_queue)


class TaskWorker:
    """任务处理器"""

    def __init__(
        self,
        queue: RedisTaskQueue,
        task_handlers: Dict[str, Callable]
    ):
        self.queue = queue
        self.task_handlers = task_handlers
        self._running = False
        self._worker_task = None

    async def _process_task(self, task: Task) -> Any:
        """处理单个任务"""
        handler = self.task_handlers.get(task.task_type)
        if not handler:
            raise ValueError(f"Unknown task type: {task.task_type}")

        return await handler(task.payload)

    async def _worker_loop(self):
        """工作循环"""
        logger.info("Task worker started")

        while self._running:
            try:
                task = await self.queue.dequeue(timeout=1)
                if task:
                    logger.debug(f"Processing task: {task.task_id}")

                    try:
                        redis = await self.queue._get_redis()
                        task_key = f"{self.queue._result_prefix}:{task.task_id}"
                        task_data = await redis.hget(task_key, "data")
                        if task_data:
                            task_dict = json.loads(task_data)
                            task_dict["started_at"] = datetime.utcnow().isoformat()
                            await redis.hset(task_key, mapping={
                                "data": json.dumps(task_dict),
                                "status": TaskStatus.RUNNING.value
                            })

                        result = await asyncio.wait_for(
                            self._process_task(task),
                            timeout=task.timeout
                        )
                        await self.queue.complete(task.task_id, result)

                    except asyncio.TimeoutError:
                        await self.queue.fail(task.task_id, f"Task timeout after {task.timeout}s", retry=True)
                    except Exception as e:
                        logger.error(f"Task execution error: {e}")
                        await self.queue.fail(task.task_id, str(e), retry=True)

            except Exception as e:
                logger.error(f"Worker loop error: {e}")
                await asyncio.sleep(1)

        logger.info("Task worker stopped")

    async def start(self):
        """启动工作器"""
        self._running = True
        self._worker_task = asyncio.create_task(self._worker_loop())

    async def stop(self):
        """停止工作器"""
        self._running = False
        if self._worker_task:
            self._worker_task.cancel()
            try:
                await self._worker_task
            except asyncio.CancelledError:
                pass


class AsyncTaskScheduler:
    """异步任务调度器"""

    def __init__(self, redis_url: str = "redis://localhost:6379/0"):
        self.queue = RedisTaskQueue(redis_url=redis_url)
        self.workers: List[TaskWorker] = []

    def register_handler(self, task_type: str, handler: Callable):
        """注册任务处理器"""
        for worker in self.workers:
            worker.task_handlers[task_type] = handler

    async def submit_task(
        self,
        task_name: str,
        task_type: str,
        payload: Dict[str, Any],
        priority: TaskPriority = TaskPriority.NORMAL,
        wait_result: bool = True,
        timeout: int = 300
    ) -> TaskResult:
        """提交任务"""
        task_id = await self.queue.enqueue(
            task_name=task_name,
            task_type=task_type,
            payload=payload,
            priority=priority,
            timeout=timeout
        )

        if wait_result:
            start_time = asyncio.get_event_loop().time
            while True:
                result = await self.queue.get_result(task_id)
                if result and result.status in [
                    TaskStatus.COMPLETED,
                    TaskStatus.FAILED,
                    TaskStatus.CANCELLED
                ]:
                    return result

                await asyncio.sleep(0.5)

                elapsed = asyncio.get_event_loop().time() - start_time()
                if elapsed > timeout:
                    return TaskResult(
                        task_id=task_id,
                        status=TaskStatus.FAILED,
                        error="Task wait timeout"
                    )

        return TaskResult(task_id=task_id, status=TaskStatus.PENDING)

    async def start_workers(self, num_workers: int = 2, task_handlers: Dict[str, Callable] = None):
        """启动工作器"""
        for _ in range(num_workers):
            worker = TaskWorker(
                queue=self.queue,
                task_handlers=task_handlers or {}
            )
            await worker.start()
            self.workers.append(worker)

    async def stop_workers(self):
        """停止所有工作器"""
        for worker in self.workers:
            await worker.stop()
        self.workers.clear()


task_scheduler = AsyncTaskScheduler()
