"""服务端文件系统访问白名单守卫。

背景:修复 `POST /api/v1/projects/{id}/sync` 与 `POST /api/v1/sync/tasks` 的
任意路径扫描缺陷(走查缺陷 #1/#2)。此前端点把请求体里的 `source_dir` 直接
交给 `Path(source).rglob("*")` 递归遍历并 `import_file()` 导入,登录用户可
指定 `C:\\`、`/etc` 等任意目录,既造成资源耗尽,又把目录结构经 `source_dir`
回显字段外泄。

策略(两层防线,缺一不可):
  1. **路径白名单**:`source_dir` 解析(`resolve()`)后必须落在
     `allowed_sync_roots()` 列出的任一根目录之内(含根本身)。符号链接、
     `..`、UNC 路径都会被 `resolve()` 归一化,无法绕过。
  2. **权限提升**:两个端点必须挂 `require_action(Resource.SYSTEM, Action.EXECUTE)`
     —— 数据同步是服务器侧出站/资源密集型操作,权限矩阵已定义
     `{admin, superadmin}`,与 `POST /dbconn/*`、`/backup/restore` 同一档。

注意:**只调用 `resolve()` 不够**,必须再做 `is_relative_to()` 判定;
`Path("...").exists()` 也无法阻止目录穿越。
"""
from __future__ import annotations

import uuid
from pathlib import Path

from app.core.errors import bad_request
from app.core.logging import get_logger

logger = get_logger("audit.services.path_guards")


def repo_root() -> Path:
    """仓库根目录(`app/services/path_guards.py` 上两级)。"""
    return Path(__file__).resolve().parents[2]


def allowed_sync_roots() -> list[Path]:
    """数据同步源目录的允许根集合(全部 `resolve()` 后的绝对路径)。

    默认白名单:
      - `<repo>/audit_data`(本地落盘采集区)
      - `<repo>/data/audit_data`(容器内嵌路径)
      - `<repo>/资源收集`(法规/案例语料库,已知会被采集)
      - `<repo>/knowledge_base`(知识库语料)
      - `<repo>/test_data`(测试夹具)

    要新增根,请在这里显式列出,不要从请求体里读取。
    """
    root = repo_root()
    candidates = [
        root / "audit_data",
        root / "data" / "audit_data",
        root / "资源收集",
        root / "knowledge_base",
        root / "test_data",
    ]
    return [c for c in candidates if c.exists()]


def resolve_sync_source(source: str) -> Path:
    """校验并解析 `source_dir`,拒绝任何落在白名单之外的路径。

    Args:
        source: 调用方传入的目录字符串(可能是绝对/相对/含 `..`)。

    Returns:
        解析后的绝对路径(必然位于 `allowed_sync_roots()` 之一内)。

    Raises:
        AppError(400): 路径不存在、不是目录、或不在白名单内。
    """
    if not source or not isinstance(source, str):
        raise bad_request("source_dir 不能为空")
    stripped = source.strip()
    if not stripped:
        raise bad_request("source_dir 不能为空")

    try:
        sp = Path(stripped).expanduser().resolve()
    except (OSError, RuntimeError) as e:
        raise bad_request(f"source_dir 无法解析: {e}") from e

    if not sp.exists():
        raise bad_request(f"源目录不存在: {source}")
    if not sp.is_dir():
        raise bad_request(f"source_dir 必须是目录, 收到文件路径: {source}")

    roots = allowed_sync_roots()
    for root in roots:
        try:
            if sp == root or sp.is_relative_to(root):
                logger.info("source_dir 校验通过: %s (root=%s)", sp, root)
                return sp
        except (OSError, ValueError):
            continue

    logger.warning(
        "source_dir 拒绝(不在白名单内): %s, 允许的根=%s",
        sp, [str(r) for r in roots],
    )
    raise bad_request(
        f"source_dir 必须位于允许的根目录之一内, 收到: {source}。"
        f"允许的根: {[str(r) for r in roots] or '(空,请联系管理员)'}"
    )


def validate_document_id(document_id: str) -> str:
    """校验 `document_id` 必须是合法 UUID 字符串,否则 400。

    背景(走查缺陷 #3):`document.py` 多处把 `document_id` 直接拼进
    `glob(f"{document_id}*")`,无格式校验。`?`、`*`、`[`、`]` 等
    glob 元字符让"知道任一 UUID 前缀"的攻击者能匹配/读到/删到
    upload_dir 里任意文档。把所有受glob路径保护的入口前置本函数
    后,glob 模式退化为字面常量前缀,通配面归零。
    """
    if not document_id or not isinstance(document_id, str):
        raise bad_request("document_id 不能为空")
    try:
        parsed = uuid.UUID(document_id)
    except (ValueError, AttributeError, TypeError) as e:
        raise bad_request(f"document_id 不是合法 UUID: {document_id!r}") from e
    # 统一返回 36 字符小写连字符形态,与 upload 时的 str(uuid4()) 输出对齐,
    # 防止 `UUID("{...}")`/大写形态绕过字符串前缀匹配。
    return str(parsed)


def validate_project_id_for_path(project_id: str, *, allow_empty: bool = False) -> str:
    """校验用作文件路径片段的 `project_id` 必须是合法 UUID(或允许的空串)。

    背景(走查缺陷 #4):`upload-batch` 与 `list_project_documents` 把
    `project_id` 直接拼进 `upload_dir / f"project_{project_id}"` 后
    `mkdir(parents=True)`,无任何白名单。`project_id=../../../tmp/evil`
    会让 `Path` 解析成 `upload_dir/project_../../../tmp/evil`,在
    upload_dir 之外建目录,后续 zip 解压把白名单内文件写入外部路径。

    本函数把 `project_id` 收紧为"空串或合法 UUID 字符串",从源头堵住
    路径穿越;调用方仍应再做一次 `target.resolve().is_relative_to(project_dir.resolve())`
    的纵深防御(已在 `_extract_zip_members_sync` 与 upload 落盘处实施)。
    """
    if project_id is None:
        if allow_empty:
            return ""
        raise bad_request("project_id 不能为空")
    if not isinstance(project_id, str):
        raise bad_request(f"project_id 必须是字符串, 收到: {type(project_id).__name__}")
    stripped = project_id.strip()
    if not stripped:
        if allow_empty:
            return ""
        raise bad_request("project_id 不能为空")
    try:
        parsed = uuid.UUID(stripped)
    except (ValueError, AttributeError, TypeError) as e:
        raise bad_request(f"project_id 不是合法 UUID: {stripped!r}") from e
    return str(parsed)


__all__ = [
    "allowed_sync_roots",
    "repo_root",
    "resolve_sync_source",
    "validate_document_id",
    "validate_project_id_for_path",
]
