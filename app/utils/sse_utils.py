"""
SSE流式响应工具
提供统一的Server-Sent Events生成器和模式
"""

import json
import asyncio
from typing import AsyncGenerator, Dict, Any, Optional
from fastapi.responses import StreamingResponse


class SSEGenerator:
    """SSE事件生成器"""
    
    @staticmethod
    def format_event(data: Dict[str, Any]) -> str:
        """格式化SSE事件数据"""
        return f"data: {json.dumps(data, ensure_ascii=False)}\n\n"
    
    @staticmethod
    async def progress_generator(
        get_progress: callable,
        interval: float = 1.0,
        completed_flag: Optional[str] = "completed"
    ) -> AsyncGenerator[str, None]:
        """进度生成器
        
        Args:
            get_progress: 返回进度数据的函数
            interval: 发送间隔（秒）
            completed_flag: 标记完成的字段名
        """
        while True:
            progress_data = get_progress()
            yield SSEGenerator.format_event(progress_data)
            
            if completed_flag and progress_data.get(completed_flag):
                break
            
            await asyncio.sleep(interval)
    
    @staticmethod
    def create_streaming_response(
        get_progress: callable,
        interval: float = 1.0,
        completed_flag: Optional[str] = "completed"
    ) -> StreamingResponse:
        """创建SSE流式响应"""
        return StreamingResponse(
            SSEGenerator.progress_generator(get_progress, interval, completed_flag),
            media_type="text/event-stream"
        )


async def sse_event_generator(
    data_func: callable,
    interval: float = 1.0,
    stop_condition: callable = None
) -> AsyncGenerator[str, None]:
    """通用SSE事件生成器
    
    Args:
        data_func: 返回数据的函数
        interval: 发送间隔（秒）
        stop_condition: 停止条件函数，返回bool
    """
    while True:
        data = data_func()
        yield f"data: {json.dumps(data, ensure_ascii=False)}\n\n"
        
        if stop_condition and stop_condition(data):
            break
            
        await asyncio.sleep(interval)