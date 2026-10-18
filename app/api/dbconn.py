"""DB 连接管理 API"""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.core.permissions import Action, Resource, require_action
from app.infrastructure.dbconn.manager import get_db_manager
from app.infrastructure.dbconn.models import DBConnection, DBType

router = APIRouter(tags=["dbconn"])


class DBConnectionRequest(BaseModel):
    """数据库连接请求"""
    name: str
    type: DBType
    host: str
    port: int = 0
    username: str
    password: str
    database: str
    # R4: 重命名 schema → schema_name,避免 shadow BaseModel.schema()
    schema_name: str | None = Field(default=None, alias="schema")


class DBConnectionResponse(BaseModel):
    """数据库连接响应"""
    name: str
    type: str
    host: str
    port: int
    database: str


class TestConnectionRequest(BaseModel):
    """测试连接请求"""
    connection: DBConnectionRequest


@router.get("/", response_model=list[DBConnectionResponse])
async def list_connections(user: dict = Depends(require_action(Resource.SYSTEM, Action.READ))):
    """列出所有数据库连接"""
    manager = get_db_manager()
    connections = manager.list_connections()
    return [
        DBConnectionResponse(
            name=conn["name"],
            type=conn["type"],
            host=conn["host"],
            port=conn["port"],
            database=conn["database"],
        )
        for conn in connections
    ]


@router.post("/test")
async def test_connection(user: dict = Depends(require_action(Resource.SYSTEM, Action.EXECUTE)), req: TestConnectionRequest = ...):
    """测试数据库连接"""
    conn = DBConnection(
        name=req.connection.name,
        type=req.connection.type,
        host=req.connection.host,
        port=req.connection.port,
        username=req.connection.username,
        password=req.connection.password,
        database=req.connection.database,
        schema=req.connection.schema_name,
    )
    manager = get_db_manager()
    success = await manager.test_connection(conn)
    return {"success": success}


@router.post("/add")
async def add_connection(user: dict = Depends(require_action(Resource.SYSTEM, Action.EXECUTE)), req: DBConnectionRequest = ...):
    """添加数据库连接"""
    conn = DBConnection(
        name=req.name,
        type=req.type,
        host=req.host,
        port=req.port,
        username=req.username,
        password=req.password,
        database=req.database,
        schema=req.schema_name,
    )
    manager = get_db_manager()
    await manager.add_connection(conn)
    return {"message": f"Connection {req.name} added", "type": req.type.value}


@router.delete("/{name}")
async def remove_connection(user: dict = Depends(require_action(Resource.SYSTEM, Action.EXECUTE)), name: str = ...):
    """移除数据库连接"""
    manager = get_db_manager()
    if manager.get_connection(name) is None:
        raise HTTPException(status_code=404, detail=f"Connection {name} not found")
    await manager.remove_connection(name)
    return {"message": f"Connection {name} removed"}
