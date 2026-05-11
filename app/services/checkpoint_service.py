"""
Checkpoint and Resume Service
Implements task state persistence and recovery for long-running tasks
"""

import json
import pickle
from datetime import datetime, timedelta, timezone
from typing import Dict, Any, Optional, List
from enum import Enum

import redis.asyncio as redis
from app.core.logger import logger
from sqlalchemy import select, and_, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models_optimization import TaskState, TaskStatus
from app.database.config import get_async_session
from app.core.config import settings


class CheckpointManager:
    """
    Checkpoint manager for task state persistence and recovery
    
    Features:
    - Task state persistence (Redis + PostgreSQL)
    - Progress tracking
    - Task recovery from checkpoint
    - State integrity validation
    - Automatic cleanup
    """
    
    def __init__(self):
        self.redis_client: Optional[redis.Redis] = None
        self.checkpoint_ttl = 86400  # 24 hours
    
    async def connect(self):
        """Connect to Redis"""
        if not self.redis_client:
            self.redis_client = redis.from_url(
                settings.REDIS_URL,
                encoding="utf-8",
                decode_responses=True,
            )
    
    async def disconnect(self):
        """Disconnect from Redis"""
        if self.redis_client:
            await self.redis_client.close()
            self.redis_client = None
    
    async def save_checkpoint(
        self,
        task_id: str,
        stage: str,
        progress: float,
        checkpoint_data: Dict[str, Any],
        task_type: str = None,
    ) -> bool:
        """
        Save task checkpoint
        
        Args:
            task_id: Task ID
            stage: Current stage name
            progress: Progress (0.0 - 1.0)
            checkpoint_data: Checkpoint data
            task_type: Task type (optional)
        
        Returns:
            True if successful
        """
        try:
            # Save to Redis (fast access)
            await self.connect()
            
            checkpoint_key = f"checkpoint:{task_id}"
            checkpoint = {
                "task_id": task_id,
                "stage": stage,
                "progress": progress,
                "checkpoint_data": checkpoint_data,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "task_type": task_type,
            }
            
            await self.redis_client.setex(
                checkpoint_key,
                self.checkpoint_ttl,
                json.dumps(checkpoint, ensure_ascii=False),
            )
            
            # Save progress separately for quick access
            progress_key = f"progress:{task_id}"
            await self.redis_client.setex(
                progress_key,
                self.checkpoint_ttl,
                str(progress),
            )
            
            # Save to PostgreSQL (persistent)
            async with get_async_session() as session:
                # Check if task exists
                result = await session.execute(
                    select(TaskState).where(TaskState.task_id == task_id)
                )
                task_state = result.scalar_one_or_none()
                
                if task_state:
                    # Update existing task
                    task_state.task_status = TaskStatus.RUNNING
                    task_state.task_progress = progress
                    task_state.checkpoint_data = checkpoint_data
                else:
                    # Create new task
                    task_state = TaskState(
                        task_id=task_id,
                        task_type=task_type or "unknown",
                        task_status=TaskStatus.RUNNING,
                        task_progress=progress,
                        checkpoint_data=checkpoint_data,
                    )
                    session.add(task_state)
                
                await session.commit()
            
            logger.debug(
                f"Checkpoint saved: task={task_id}, stage={stage}, progress={progress:.2%}"
            )
            
            return True
            
        except Exception as e:
            logger.error(f"Failed to save checkpoint: {e}")
            return False
    
    async def load_checkpoint(
        self,
        task_id: str,
    ) -> Optional[Dict[str, Any]]:
        """
        Load task checkpoint
        
        Args:
            task_id: Task ID
        
        Returns:
            Checkpoint data if exists
        """
        try:
            # Try Redis first (fast)
            await self.connect()
            
            checkpoint_key = f"checkpoint:{task_id}"
            checkpoint_json = await self.redis_client.get(checkpoint_key)
            
            if checkpoint_json:
                checkpoint = json.loads(checkpoint_json)
                logger.debug(f"Checkpoint loaded from Redis: task={task_id}")
                return checkpoint
            
            # Try PostgreSQL (persistent)
            async with get_async_session() as session:
                result = await session.execute(
                    select(TaskState).where(TaskState.task_id == task_id)
                )
                task_state = result.scalar_one_or_none()
                
                if task_state and task_state.checkpoint_data:
                    checkpoint = {
                        "task_id": str(task_state.task_id),
                        "stage": "recovered",
                        "progress": float(task_state.task_progress),
                        "checkpoint_data": task_state.checkpoint_data,
                        "timestamp": task_state.created_at.isoformat(),
                        "task_type": task_state.task_type,
                    }
                    
                    logger.debug(f"Checkpoint loaded from PostgreSQL: task={task_id}")
                    return checkpoint
            
            logger.debug(f"No checkpoint found: task={task_id}")
            return None
            
        except Exception as e:
            logger.error(f"Failed to load checkpoint: {e}")
            return None
    
    async def get_progress(
        self,
        task_id: str,
    ) -> Optional[float]:
        """
        Get task progress
        
        Args:
            task_id: Task ID
        
        Returns:
            Progress value (0.0 - 1.0)
        """
        try:
            await self.connect()
            
            progress_key = f"progress:{task_id}"
            progress_str = await self.redis_client.get(progress_key)
            
            if progress_str:
                return float(progress_str)
            
            return None
            
        except Exception as e:
            logger.error(f"Failed to get progress: {e}")
            return None
    
    async def update_status(
        self,
        task_id: str,
        status: TaskStatus,
        error_message: str = None,
    ) -> bool:
        """
        Update task status
        
        Args:
            task_id: Task ID
            status: New status
            error_message: Error message (if failed)
        
        Returns:
            True if successful
        """
        try:
            async with get_async_session() as session:
                result = await session.execute(
                    select(TaskState).where(TaskState.task_id == task_id)
                )
                task_state = result.scalar_one_or_none()
                
                if task_state:
                    task_state.task_status = status
                    
                    if status == TaskStatus.COMPLETED:
                        task_state.completed_at = datetime.now(timezone.utc)
                        task_state.task_progress = 1.0
                    elif status == TaskStatus.RUNNING and not task_state.started_at:
                        task_state.started_at = datetime.now(timezone.utc)
                    elif status == TaskStatus.FAILED:
                        task_state.error_message = error_message
                    
                    await session.commit()
                    
                    logger.debug(f"Task status updated: task={task_id}, status={status.value}")
                    return True
                
                return False
                
        except Exception as e:
            logger.error(f"Failed to update status: {e}")
            return False
    
    async def validate_checkpoint(
        self,
        checkpoint: Dict[str, Any],
    ) -> bool:
        """
        Validate checkpoint integrity
        
        Args:
            checkpoint: Checkpoint data
        
        Returns:
            True if valid
        """
        try:
            # Check required fields
            required_fields = ["task_id", "stage", "progress", "checkpoint_data"]
            
            for field in required_fields:
                if field not in checkpoint:
                    logger.warning(f"Checkpoint missing field: {field}")
                    return False
            
            # Validate progress range
            progress = checkpoint["progress"]
            if not (0.0 <= progress <= 1.0):
                logger.warning(f"Invalid progress value: {progress}")
                return False
            
            # Validate checkpoint data
            checkpoint_data = checkpoint["checkpoint_data"]
            if not isinstance(checkpoint_data, dict):
                logger.warning("Checkpoint data is not a dictionary")
                return False
            
            return True
            
        except Exception as e:
            logger.error(f"Checkpoint validation failed: {e}")
            return False
    
    async def cleanup_checkpoint(
        self,
        task_id: str,
    ) -> bool:
        """
        Clean up checkpoint after task completion
        
        Args:
            task_id: Task ID
        
        Returns:
            True if successful
        """
        try:
            await self.connect()
            
            # Remove from Redis
            checkpoint_key = f"checkpoint:{task_id}"
            progress_key = f"progress:{task_id}"
            
            await self.redis_client.delete(checkpoint_key, progress_key)
            
            logger.debug(f"Checkpoint cleaned up: task={task_id}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to cleanup checkpoint: {e}")
            return False
    
    async def list_running_tasks(
        self,
        task_type: str = None,
    ) -> List[Dict[str, Any]]:
        """
        List all running tasks
        
        Args:
            task_type: Filter by task type (optional)
        
        Returns:
            List of running tasks
        """
        try:
            async with get_async_session() as session:
                query = select(TaskState).where(
                    TaskState.task_status == TaskStatus.RUNNING
                )
                
                if task_type:
                    query = query.where(TaskState.task_type == task_type)
                
                result = await session.execute(query)
                tasks = result.scalars().all()
                
                return [
                    {
                        "task_id": str(task.task_id),
                        "task_type": task.task_type,
                        "progress": float(task.task_progress),
                        "started_at": task.started_at.isoformat() if task.started_at else None,
                    }
                    for task in tasks
                ]
                
        except Exception as e:
            logger.error(f"Failed to list running tasks: {e}")
            return []
    
    async def recover_interrupted_tasks(self) -> List[str]:
        """
        Recover interrupted tasks (e.g., after system restart)
        
        Returns:
            List of recovered task IDs
        """
        try:
            # Find tasks that were running but not completed
            async with get_async_session() as session:
                result = await session.execute(
                    select(TaskState).where(
                        and_(
                            TaskState.task_status == TaskStatus.RUNNING,
                            TaskState.started_at.isnot(None),
                        )
                    )
                )
                tasks = result.scalars().all()
                
                recovered_ids = []
                
                for task in tasks:
                    # Check if checkpoint exists
                    checkpoint = await self.load_checkpoint(str(task.task_id))
                    
                    if checkpoint:
                        # Mark as pending for re-execution
                        task.task_status = TaskStatus.PENDING
                        recovered_ids.append(str(task.task_id))
                        
                        logger.info(f"Task recovered: {task.task_id}")
                    else:
                        # No checkpoint, mark as failed
                        task.task_status = TaskStatus.FAILED
                        task.error_message = "Task interrupted, no checkpoint available"
                        
                        logger.warning(f"Task failed (no checkpoint): {task.task_id}")
                
                await session.commit()
                
                logger.info(f"Recovered {len(recovered_ids)} interrupted tasks")
                return recovered_ids
                
        except Exception as e:
            logger.error(f"Failed to recover interrupted tasks: {e}")
            return []


class ResumableTask:
    """
    Base class for resumable tasks
    
    Usage:
        class MyTask(ResumableTask):
            async def execute_stage1(self):
                # Stage 1 logic
                await self.save_checkpoint("stage1", 0.3, {"data": ...})
            
            async def execute_stage2(self):
                # Stage 2 logic
                await self.save_checkpoint("stage2", 0.6, {"data": ...})
    """
    
    def __init__(self, task_id: str, task_type: str):
        self.task_id = task_id
        self.task_type = task_type
        self.checkpoint_manager = CheckpointManager()
        self.current_stage = None
        self.current_progress = 0.0
    
    async def save_checkpoint(
        self,
        stage: str,
        progress: float,
        checkpoint_data: Dict[str, Any],
    ):
        """Save checkpoint"""
        self.current_stage = stage
        self.current_progress = progress
        
        await self.checkpoint_manager.save_checkpoint(
            task_id=self.task_id,
            stage=stage,
            progress=progress,
            checkpoint_data=checkpoint_data,
            task_type=self.task_type,
        )
    
    async def load_checkpoint(self) -> Optional[Dict[str, Any]]:
        """Load checkpoint"""
        return await self.checkpoint_manager.load_checkpoint(self.task_id)
    
    async def execute(self):
        """Execute task with checkpoint support"""
        # Try to load checkpoint
        checkpoint = await self.load_checkpoint()
        
        if checkpoint:
            # Validate checkpoint
            if not await self.checkpoint_manager.validate_checkpoint(checkpoint):
                logger.warning(f"Invalid checkpoint, starting from beginning: {self.task_id}")
                checkpoint = None
        
        # Execute from checkpoint or beginning
        if checkpoint:
            logger.info(f"Resuming from checkpoint: {self.task_id}, stage={checkpoint['stage']}")
            await self.resume_from_checkpoint(checkpoint)
        else:
            logger.info(f"Starting new task: {self.task_id}")
            await self.execute_from_beginning()
        
        # Cleanup checkpoint
        await self.checkpoint_manager.cleanup_checkpoint(self.task_id)
    
    async def execute_from_beginning(self):
        """Execute from beginning (override in subclass)"""
        raise NotImplementedError
    
    async def resume_from_checkpoint(self, checkpoint: Dict[str, Any]):
        """Resume from checkpoint (override in subclass)"""
        raise NotImplementedError


# Global checkpoint manager instance
checkpoint_manager = CheckpointManager()


async def get_checkpoint_manager() -> CheckpointManager:
    """Get checkpoint manager instance"""
    if not checkpoint_manager.redis_client:
        await checkpoint_manager.connect()
    return checkpoint_manager
