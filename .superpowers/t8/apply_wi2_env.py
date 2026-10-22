#!/usr/bin/env python3
"""Task 8 WI-2：改 `.env.example` 的生效行（R-H33 裁定第 1 条）。

姿势是本仓既有那一条：读字节 → 逐条替换（**每条锚点必须唯一**，否则不写回）→ 写字节 →
打印改前/改后读数。行尾一律 LF（`pathlib.write_text()` 在这台机器上会吐 CRLF，
`.gitattributes` 又要求 `* text=auto eol=lf`，所以这里只走 bytes）。
"""
from __future__ import annotations

from pathlib import Path

ENV = Path(r"D:/工作/audit/.env.example")

NEW_RUN_ENV = """# ─── 运行环境 ───
# 模板的**生效**值是 development（HUSH Task 8 / R-H33）。改前这一行是 production，
# 而本文件当时连 DEFAULT_ADMIN_PASSWORD 这个键都没提过一行 —— 生产分支对它的态度是
# "没有就拒绝启动"（app/core/config.py:576-578），于是"照抄本文件的人"拿到的是一台
# **起不来的后端**（常驻判据：
# tests/test_human_journey_findings.py::test_f9_env_example_boots_a_settings_when_copied_verbatim）。
#
# ⚠️ 真要上线**不许**沿用这一行：必须显式改回 ENV=production，并且必须由**进程环境**（不是本文件）
#   给 DEFAULT_ADMIN_PASSWORD 与一个非占位的 SECRET_KEY；生产分支还会额外要求
#   DEEPSEEK_API_KEY（真 provider 时）与收紧后的 CORS_ORIGINS。
#   为什么这一行改窄了不会让线上静默变成开发态：docker-compose.prod.yml 的 backend 服务
#   在自己的 environment: 段里钉了 `- ENV=production` / `- DEBUG=false`（:192-193），
#   而 compose 的 environment 优先级高于 env_file: .env —— 注意这半句是 **Docker 文档口径**，
#   本机没有 docker（KNOWN_GAPS N64/N84 同一族），这一条**不是本机实测**。
#   判据也守不住那一面：它只读本文件，不读 compose。
ENV=development
DEBUG=false
LOG_LEVEL=INFO
"""

NEW_SECRET_NOTE = """# ⚠️ 本文件是示例，绝不能填真实密钥：它是 JWT 签名根，一旦提交就等于公开，
#    所有照抄本文件的部署会共享同一把钥匙（互相可伪造 admin token）。
#    开发态还要多知道一句：下面这个 CHANGE_ME… 值会被代码当**弱密钥忽略**
#    （app/core/config.py 的 _is_weak_secret + _ensure_secret_key），真正生效的是
#    data/.secret_key 里那份自动生成的；所以"把这一行改成一个看起来很随机的串"既不会
#    让开发态起不来，也不会让生产态变安全，只会把凭据写进一个入库文件。
#    常驻判据：test_f9_env_example_never_carries_an_active_credential_line
#    （它断的是"本文件里凡是生效的凭据行，必须是代码自己会拒绝的形状"）。
SECRET_KEY=CHANGE_ME_generate_with__python_-c__import_secrets_print_secrets_token_urlsafe_43

# ─── 管理员口令（只经进程环境给，**绝不写进本文件**）───
# 开发/测试形态不给这一行是可以的：config 生成一次并**持久复用**
# data/.generated_admin_password（那是 F-1 / N62 的修法），那个文件里的值就是本机生效的
# admin 登录口令 —— 读它 = 拿凭据，本机 ACL 下任何登录用户都读得到（docs/OPERATIONS.md §6.1b）。
# 生产形态必须给，不给就拒绝启动（app/core/config.py:576-578），且由部署系统注入：
# DEFAULT_ADMIN_PASSWORD=
#   ↑ 保持注释态。取消注释并填值 = 把凭据写进入库文件，上面那条判据会红。
"""

NEW_EMBEDDING_NOTE = """# ─── 嵌入/向量（与 LLM_PROVIDER 是**同一族**"这台机器上有没有真东西"的问题）───
# 取值 ollama | hash | auto（口径见 app/core/config.py 的 embedding_provider 字段说明）：
# auto = 尝试语义嵌入，**失败就报错**，不静默退回哈希。本机既装不上 chromadb 也装不上
# sentence-transformers（cp312/Windows 无 wheel，KNOWN_GAPS N64），所以照抄 auto 的人会在
# 向量化那一步撞到报错 —— 本机开发/演示请显式给 hash。
# HUSH 注进子进程的就是 LLM_PROVIDER=mock + EMBEDDING_PROVIDER=hash
# （scripts/hush_server.py 的 build_server_env），见 docs/OPERATIONS.md §0 的"两种口径分开写"。
# EMBEDDING_PROVIDER=hash

"""

HEADER_NOTE = """# 注意：本文件里的 SECRET_KEY / DB_PASSWORD / REDIS_PASSWORD / GRAFANA_* 都是**公开占位值**
#       （CHANGE_ME… 形状），不是"本机随机值"—— 本文件是入库的，任何人都看得到这些串。
#       开发态代码会忽略弱/占位的 SECRET_KEY 并落 data/.secret_key；
#       生产态对同一个值直接拒绝启动（app/core/config.py 的 _ensure_secret_key）。
#       ⇒ 任何多人或暴露网络的环境必须自己生成强值，而且**不要**把真值写回本文件。
#       .env 已被 .gitignore 忽略，不会被提交。
"""

REPLACEMENTS = [
    # (改前锚点, 改后文本)
    ("""# 注意：本文件中的 SECRET_KEY / REDIS_PASSWORD 为本地示例随机值，
#       仅供本机开发/演示使用。任何多人或暴露网络环境请替换为自有强值。
#       .env 已被 .gitignore 忽略，不会被提交。
""", HEADER_NOTE),
    ("""# ─── 运行环境 ───
ENV=production
DEBUG=false
LOG_LEVEL=INFO
""", NEW_RUN_ENV),
    ("""# ⚠️ 本文件是示例，绝不能填真实密钥：它是 JWT 签名根，一旦提交就等于公开，
#    所有照抄本文件的部署会共享同一把钥匙（互相可伪造 admin token）。
SECRET_KEY=CHANGE_ME_generate_with__python_-c__import_secrets_print_secrets_token_urlsafe_43
""", NEW_SECRET_NOTE),
    ("""# ─── 监控面板 ───""", NEW_EMBEDDING_NOTE + """# ─── 监控面板 ───"""),
]


def main() -> int:
    raw = ENV.read_bytes()
    text = raw.decode("utf-8")
    before = {"bytes": len(raw), "CRLF": raw.count(b"\r\n"), "LF": raw.count(b"\n")}
    for index, (anchor, replacement) in enumerate(REPLACEMENTS, start=1):
        count = text.count(anchor)
        if count != 1:
            print(f"锚点 {index} 命中 {count} 次（要求恰好 1 次）⇒ **不写回**，本脚本什么也没改")
            print(repr(anchor[:80]))
            return 1
        text = text.replace(anchor, replacement)
    out = text.encode("utf-8")
    ENV.write_bytes(out)
    after = ENV.read_bytes()
    stats = {"bytes": len(after), "CRLF": after.count(b"\r\n"), "LF": after.count(b"\n")}
    print(f"改前 {before}")
    print(f"改后 {stats}")
    print("active ENV:", [ln for ln in after.decode("utf-8").splitlines() if ln.startswith("ENV=")])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
