# 审计系统统一端口部署指南

## 概述

本文档说明如何将审计系统的前后端部署到**单一端口(4080)**，通过Nginx反向代理实现零CORS配置。

## 架构图

```
┌─────────────────────────────────────────────────────────────┐
│                      Nginx (端口 4080)                        │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│   用户访问: http://your-server:4080                         │
│                                                             │
│   ├── /              → 前端静态资源 (Vue SPA)              │
│   ├── /api/*         → 后端API服务 (FastAPI)               │
│   ├── /docs          → Swagger API文档                      │
│   └── /health        → 健康检查端点                         │
│                                                             │
└─────────────────────────────────────────────────────────────┘
          │                              │
          ▼                              ▼
   ┌─────────────┐              ┌─────────────┐
   │  前端 dist  │              │ 后端 FastAPI│
   │  (静态文件) │              │   :4080    │
   └─────────────┘              └─────────────┘
```

## 部署步骤

### 1. 准备环境

```bash
# 安装 Nginx (Linux)
sudo apt update
sudo apt install nginx

# Windows 下载 Nginx: https://nginx.org/en/download.html
```

### 2. 构建前端

```bash
cd frontend
npm install
npm run build    # 构建生产版本到 dist/
```

### 3. 配置 Nginx

#### Linux/Mac 配置

```bash
# 复制前端构建产物到 web 目录
sudo mkdir -p /var/www/audit-system
sudo cp -r frontend/dist/* /var/www/audit-system/

# 复制 Nginx 配置
sudo cp deploy/nginx/audit-system.conf /etc/nginx/sites-available/audit-system
sudo ln -s /etc/nginx/sites-available/audit-system /etc/nginx/sites-enabled/

# 测试配置
sudo nginx -t

# 重启 Nginx
sudo systemctl restart nginx
```

#### Windows 配置

```powershell
# 复制前端构建产物
mkdir C:\inetpub\wwwroot\audit-system
xcopy /E /I frontend\dist C:\inetpub\wwwroot\audit-system\

# 编辑 nginx.conf，添加 server 块内容
# 复制 deploy\nginx\audit-system.conf 内容到 nginx.conf 的 http 块中

# 启动 Nginx
cd C:\nginx
nginx.exe
```

### 4. 启动后端服务

```bash
# 确保后端在4080端口运行
python -m uvicorn app.main:app --host 0.0.0.0 --port 4080
```

### 5. 验证部署

访问 `http://localhost:4080` 验证：

```bash
# 测试前端页面
curl http://localhost:4080

# 测试 API
curl http://localhost:4080/api/v1/auth/register

# 测试健康检查
curl http://localhost:4080/health
```

## 关键配置文件

### Nginx 配置要点

```nginx
server {
    listen 4080;

    # 前端静态文件
    root /var/www/audit-system/dist;
    index index.html;

    # SPA 路由支持
    location / {
        try_files $uri $uri/ /index.html;
    }

    # API 反向代理
    location /api/ {
        proxy_pass http://127.0.0.1:4080;
        # ... 其他 proxy 设置
    }
}
```

### 前端 API 配置

生产环境使用相对路径，由 Nginx 代理到后端：

```typescript
// api.ts
const getBaseURL = () => {
  if (import.meta.env.VITE_API_BASE_URL) {
    return `${import.meta.env.VITE_API_BASE_URL}/api/v1`
  }
  return '/api/v1'  // 生产环境使用相对路径
}
```

## 部署检查清单

- [ ] 前端构建成功 (`npm run build`)
- [ ] 前端 dist 文件夹已部署到 web 目录
- [ ] Nginx 配置已添加并测试通过
- [ ] 后端服务在 4080 端口运行
- [ ] 防火墙开放 4080 端口
- [ ] 可以访问前端页面
- [ ] 可以访问 API 文档 `/docs`
- [ ] 登录功能正常工作

## 故障排查

### 问题：前端页面空白

```bash
# 检查静态文件是否存在
ls /var/www/audit-system/

# 检查 Nginx 错误日志
tail -f /var/log/nginx/error.log
```

### 问题：API 请求 404

```bash
# 检查 Nginx 是否正确代理 /api/
curl -I http://localhost:4080/api/v1/knowledge/list

# 检查后端是否运行
curl http://localhost:4080/health
```

### 问题：CORS 错误

确认前端使用相对路径而非绝对 URL：

```typescript
// 错误 - 使用绝对 URL
baseURL: 'http://api.example.com/api/v1'

// 正确 - 使用相对路径
baseURL: '/api/v1'
```

## 性能优化

### Gzip 压缩

Nginx 配置已启用 gzip 压缩，压缩以下类型：
- `text/plain`
- `text/css`
- `application/json`
- `application/javascript`

### 静态资源缓存

```nginx
location ~* \.(js|css|png|jpg|ico|svg|woff)$ {
    expires 30d;
    add_header Cache-Control "public, immutable";
}
```

### 安全头

配置已包含以下安全头：
- `X-Frame-Options`
- `X-Content-Type-Options`
- `X-XSS-Protection`
- `Referrer-Policy`

## 快速命令参考

```bash
# 构建前端
cd frontend && npm run build

# 启动后端
python -m uvicorn app.main:app --host 0.0.0.0 --port 4080

# 重启 Nginx (Linux)
sudo systemctl restart nginx

# 测试 Nginx 配置
sudo nginx -t
```
