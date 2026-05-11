"""
审计系统优化实施脚本
自动应用推荐的优化配置
"""

import os
import secrets
from pathlib import Path


def generate_secure_key(length=64):
    """生成安全的随机密钥"""
    return secrets.token_urlsafe(length)


def update_env_file():
    """更新.env文件，应用优化配置"""
    env_file = Path(".env")
    if not env_file.exists():
        print("[FAIL] .env文件不存在")
        return False

    # 读取现有配置
    with open(env_file, "r", encoding="utf-8") as f:
        lines = f.readlines()

    # 优化配置
    optimizations = {
        # 性能优化
        "AI_REQUEST_TIMEOUT": "120",  # 增加AI超时时间
        "MAX_CONCURRENT_AI_REQUESTS": "10",  # 增加并发数
        "CACHE_TTL": "7200",  # 增加缓存时间

        # 数据库优化
        "DATABASE_POOL_SIZE": "30",  # 增加连接池
        "DATABASE_MAX_OVERFLOW": "20",
        "DATABASE_POOL_RECYCLE": "1800",

        # 安全优化
        "JWT_SECRET_KEY": generate_secure_key(64),
        "SESSION_SECRET_KEY": generate_secure_key(64),
        "ENCRYPTION_KEY": generate_secure_key(32),
        "SECRET_KEY": generate_secure_key(64),

        # 监控优化
        "MONITORING_ENABLED": "true",
    }

    # 更新配置
    updated_lines = []
    updated_keys = set()

    for line in lines:
        stripped = line.strip()
        if stripped and not stripped.startswith("#"):
            if "=" in stripped:
                key = stripped.split("=")[0].strip()
                if key in optimizations:
                    # 更新现有配置
                    updated_lines.append(f"{key}={optimizations[key]}\n")
                    updated_keys.add(key)
                    print(f"[OK] 更新配置: {key}")
                else:
                    updated_lines.append(line)
            else:
                updated_lines.append(line)
        else:
            updated_lines.append(line)

    # 添加新配置
    for key, value in optimizations.items():
        if key not in updated_keys:
            updated_lines.append(f"{key}={value}\n")
            print(f"[OK] 添加配置: {key}")

    # 写回文件
    with open(env_file, "w", encoding="utf-8") as f:
        f.writelines(updated_lines)

    print("\n[OK] .env文件更新完成")
    return True


def create_redis_config():
    """创建Redis配置文件"""
    redis_conf = """
# Redis配置
port 6379
bind 0.0.0.0
maxmemory 2gb
maxmemory-policy allkeys-lru
save 900 1
save 300 10
save 60 10000
"""

    redis_file = Path("redis.conf")
    with open(redis_file, "w", encoding="utf-8") as f:
        f.write(redis_conf.strip())

    print("[OK] Redis配置文件创建完成")
    return True


def create_docker_compose_optimized():
    """创建优化的Docker Compose配置"""
    compose_content = """
version: '3.8'

services:
  # 审计系统主服务
  audit-system:
    build: .
    ports:
      - "8080:8080"
    environment:
      - DATABASE_URL=postgresql://audit:audit123@postgres:5432/audit_db
      - REDIS_URL=redis://redis:6379
      - REDIS_ENABLED=true
    depends_on:
      - postgres
      - redis
    volumes:
      - ./uploads:/app/uploads
      - ./output:/app/output
    restart: unless-stopped
    deploy:
      resources:
        limits:
          cpus: '4'
          memory: 8G
        reservations:
          cpus: '2'
          memory: 4G

  # PostgreSQL数据库
  postgres:
    image: postgres:15-alpine
    environment:
      - POSTGRES_USER=audit
      - POSTGRES_PASSWORD=audit123
      - POSTGRES_DB=audit_db
    volumes:
      - postgres_data:/var/lib/postgresql/data
    restart: unless-stopped
    deploy:
      resources:
        limits:
          cpus: '2'
          memory: 4G

  # Redis缓存
  redis:
    image: redis:7-alpine
    command: redis-server --maxmemory 2gb --maxmemory-policy allkeys-lru
    volumes:
      - redis_data:/data
    restart: unless-stopped
    deploy:
      resources:
        limits:
          cpus: '1'
          memory: 2G

  # Nginx反向代理
  nginx:
    image: nginx:alpine
    ports:
      - "80:80"
      - "443:443"
    volumes:
      - ./nginx.conf:/etc/nginx/nginx.conf
      - ./ssl:/etc/nginx/ssl
    depends_on:
      - audit-system
    restart: unless-stopped

volumes:
  postgres_data:
  redis_data:
"""

    compose_file = Path("docker-compose.optimized.yml")
    with open(compose_file, "w", encoding="utf-8") as f:
        f.write(compose_content.strip())

    print("[OK] 优化的Docker Compose配置创建完成")
    return True


def create_nginx_config():
    """创建Nginx配置"""
    nginx_content = """
events {
    worker_connections 1024;
}

http {
    upstream audit_backend {
        server audit-system:8080;
    }

    server {
        listen 80;
        server_name localhost;

        # 重定向到HTTPS
        return 301 https://$server_name$request_uri;
    }

    server {
        listen 443 ssl;
        server_name localhost;

        ssl_certificate /etc/nginx/ssl/cert.pem;
        ssl_certificate_key /etc/nginx/ssl/key.pem;

        # 安全头
        add_header X-Frame-Options "SAMEORIGIN" always;
        add_header X-Content-Type-Options "nosniff" always;
        add_header X-XSS-Protection "1; mode=block" always;
        add_header Strict-Transport-Security "max-age=31536000; includeSubDomains" always;

        # API代理
        location /api/ {
            proxy_pass http://audit_backend;
            proxy_set_header Host $host;
            proxy_set_header X-Real-IP $remote_addr;
            proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
            proxy_set_header X-Forwarded-Proto $scheme;

            # 超时设置
            proxy_connect_timeout 60s;
            proxy_send_timeout 120s;
            proxy_read_timeout 120s;
        }

        # 前端静态文件
        location / {
            proxy_pass http://audit_backend;
            proxy_set_header Host $host;
            proxy_set_header X-Real-IP $remote_addr;
        }

        # 文件上传大小限制
        client_max_body_size 50M;
    }
}
"""

    nginx_file = Path("nginx.conf")
    with open(nginx_file, "w", encoding="utf-8") as f:
        f.write(nginx_content.strip())

    print("[OK] Nginx配置创建完成")
    return True


def create_monitoring_config():
    """创建监控配置"""
    prometheus_content = """
global:
  scrape_interval: 15s
  evaluation_interval: 15s

scrape_configs:
  - job_name: 'audit-system'
    static_configs:
      - targets: ['audit-system:9090']

  - job_name: 'postgres'
    static_configs:
      - targets: ['postgres-exporter:9187']

  - job_name: 'redis'
    static_configs:
      - targets: ['redis-exporter:9121']
"""

    prometheus_file = Path("prometheus.yml")
    with open(prometheus_file, "w", encoding="utf-8") as f:
        f.write(prometheus_content.strip())

    print("[OK] Prometheus监控配置创建完成")
    return True


def print_summary():
    """打印优化总结"""
    print("\n" + "=" * 60)
    print("优化实施总结")
    print("=" * 60)
    print("\n已完成的优化:")
    print("1. [OK] 更新.env配置文件")
    print("   - 增强安全密钥")
    print("   - 优化性能参数")
    print("   - 优化数据库连接池")
    print("\n2. [OK] 创建Redis配置")
    print("   - 内存限制: 2GB")
    print("   - LRU淘汰策略")
    print("\n3. [OK] 创建优化的Docker Compose配置")
    print("   - PostgreSQL数据库")
    print("   - Redis缓存")
    print("   - Nginx反向代理")
    print("   - 资源限制配置")
    print("\n4. [OK] 创建Nginx配置")
    print("   - HTTPS支持")
    print("   - 安全头配置")
    print("   - 代理优化")
    print("\n5. [OK] 创建监控配置")
    print("   - Prometheus配置")
    print("\n下一步操作:")
    print("1. 启动Redis: docker run -d -p 6379:6379 redis:7-alpine")
    print("2. 重启服务: python -m uvicorn app.main:app --reload")
    print("3. 验证优化: python quick_test.py")
    print("\n" + "=" * 60)


def main():
    """主函数"""
    print("=" * 60)
    print("审计系统优化实施脚本")
    print("=" * 60)
    print()

    # 执行优化
    update_env_file()
    print()

    create_redis_config()
    print()

    create_docker_compose_optimized()
    print()

    create_nginx_config()
    print()

    create_monitoring_config()
    print()

    # 打印总结
    print_summary()


if __name__ == "__main__":
    main()
