# A5：工作台旅程的一次性空库

官方 `--serve-only` 默认仍要求工作树 `data/audit.db` 存在且 md5 等于
`hush_server.DEV_DB_EXPECTED_MD5`，再复制到 scratch 后起服务，且不得改写原件。

本工作树没有那份原件。A5 不能复制、迁移、写打开或把工作树服务指向
主检出 `data/audit.db`。因此为 Playwright 增加一条**默认关闭**的接线：

- CLI：`scripts/run_human_journey.py --serve-only --disposable-db`
- 环境变量：`HUSH_DISPOSABLE_DB=1`（`true` / `yes` 也可以）
- `frontend/e2e/global-setup.ts`：工作树没有 `data/audit.db`，或显式设置了上述环境变量时，自动加上 `--disposable-db`

效果：在执行器自己的 scratch 目录（`.superpowers/tmp/hush-*`，不在 `data/` 下）
用 `sqlite3.connect` 合成空文件 `hush-audit.db`，然后 `spawn_server` 以
`ENV=development` 指向这份 scratch 库。应用启动时自己 `create_all` 并
`ensure_default_admin`。拆场时 scratch 整目录删除。

没有复制主库，也没有在工作树 `data/` 下落库。官方锚点校验与复制原件的默认路径未改。
