# Runbook: Audit System Operational Procedures

## Common Operational Procedures

### 1. Application Restart

```bash
# Graceful restart
systemctl restart audit-app

# Check status after restart
systemctl status audit-app
curl http://localhost:8000/api/v1/health
```

### 2. Log Investigation

```bash
# View recent application logs
tail -n 500 /var/log/audit/app.log

# Search for errors
grep -i "error" /var/log/audit/app.log | tail -n 100

# Search for specific request ID
grep "request_id=abc-123" /var/log/audit/app.log

# View real-time logs
tail -f /var/log/audit/app.log
```

### 3. Performance Troubleshooting

#### Slow API Responses

1. **Check Prometheus metrics**: Open Grafana dashboard, look for response time spike
2. **Check slow query log**: `SELECT * FROM pg_stat_statements ORDER BY mean_time DESC LIMIT 20`
3. **Check Redis memory**: `redis-cli info memory`
4. **Check cache hit rate**: `GET /api/v1/cache/stats`
5. **Check LLM response times**: `GET /api/v1/llm/health`
6. **Profile specific endpoint**:
   ```bash
   curl -o /dev/null -w "%{time_total}" http://localhost:8000/api/v1/audit/
   ```

#### High CPU Usage

```bash
# Check process CPU
top -p $(pgrep -f uvicorn)

# Check Python thread dumps
kill -SIGQUIT $(pgrep -f uvicorn)
```

#### High Memory Usage

```bash
# Check memory usage
ps aux | grep uvicorn

# Check for memory leaks (restart if needed)
systemctl restart audit-app
```

## Database Backup/Restore

### Backup

```bash
# Full backup
pg_dump -h localhost -U audit_user audit_db > backup_$(date +%Y%m%d_%H%M%S).sql

# Compressed backup
pg_dump -h localhost -U audit_user audit_db | gzip > backup_$(date +%Y%m%d_%H%M%S).sql.gz

# Backup specific table
pg_dump -h localhost -U audit_user -t audit_projects audit_db > projects_backup.sql
```

### Restore

```bash
# Full restore
psql -h localhost -U audit_user audit_db < backup_FILE.sql

# Restore compressed
gunzip -c backup_FILE.sql.gz | psql -h localhost -U audit_user audit_db

# Restore specific table
psql -h localhost -U audit_user audit_db < projects_backup.sql
```

### Verify Backup

```bash
# List backup contents
pg_restore --list backup_FILE.sql.gz

# Check backup size
ls -lh backup_*.sql*

# Test restore on staging
pg_dump -h localhost -U audit_user audit_db | psql -h staging -U audit_user audit_db
```

## Cache Flush Procedures

### Flush All Cache

```bash
# Flush L2 (Redis)
redis-cli FLUSHDB

# Warmup cache after flush
curl http://localhost:8000/api/v1/cache/warmup -X POST
```

### Flush Specific Keys

```bash
# Flush by pattern
redis-cli --scan --pattern "v1:knowledge:*" | xargs redis-cli DEL

# Flush user sessions
redis-cli --scan --pattern "v1:session:*" | xargs redis-cli DEL
```

### Check Cache Health

```bash
# Redis health
redis-cli ping
redis-cli info memory
redis-cli info clients

# Application cache stats
curl http://localhost:8000/api/v1/cache/stats
```

## LLM Provider Switching

### Switch Primary Provider

1. Edit `.env`:
   ```
   OLLAMA_BASE_URL=http://new-server:11434
   OLLAMA_MODEL=new-model-name
   ```
2. Restart application: `systemctl restart audit-app`
3. Verify health: `curl http://localhost:8000/api/v1/llm/health`
4. Test chat: `curl http://localhost:8000/api/v1/ai/chat -d '{"messages": [{"role": "user", "content": "test"}]}'`

### Enable/Disable Fallback Provider

1. Edit `.env`:
   ```
   DEEPSEEK_API_KEY=your-api-key  # Set to enable, empty to disable
   DEEPSEEK_BASE_URL=https://api.deepseek.com
   ```
2. Restart application
3. Verify in health response that fallback is available

### Troubleshoot LLM Issues

1. Check LLM health: `GET /api/v1/llm/health`
2. Check provider scores in response
3. Check logs for LLM errors: `grep "LLM" /var/log/audit/app.log`
4. Verify Ollama is running: `curl http://localhost:11434/api/tags`
5. Check Ollama model: `ollama list`

## Error Investigation Guide

### 500 Internal Server Error

1. Check application logs immediately
2. Check if database is accessible
3. Check if Redis is accessible
4. Check if LLM provider is available
5. Check for recent deployments that may have caused the issue

### 502/503/504 Gateway Errors

1. Check if application is running: `systemctl status audit-app`
2. Check if application is listening: `netstat -tlnp | grep 8000`
3. Check nginx logs: `tail -n 100 /var/log/nginx/error.log`
4. Check if backend is reachable: `curl http://127.0.0.1:8000/api/v1/health`

### 401 Unauthorized

1. Verify token validity
2. Check SECRET_KEY hasn't changed
3. Check user is active in database
4. Check auth middleware logs

### 429 Too Many Requests

1. Check rate limiting configuration
2. Check which endpoint is being rate-limited
3. Verify if client needs higher rate limit tier

## Performance Troubleshooting

### Database Slow Queries

```sql
-- Enable slow query logging (if not enabled)
ALTER SYSTEM SET log_min_duration_statement = 1000;
SELECT pg_reload_conf();

-- View current slow queries
SELECT query, calls, mean_time, total_time
FROM pg_stat_statements
ORDER BY mean_time DESC
LIMIT 20;
```

### Vector Store Issues

1. Check ChromaDB health: `curl http://localhost:8000/api/v1/vector/health`
2. Check vector count: `curl http://localhost:8000/api/v1/vector/stats`
3. Rebuild index if needed: `curl -X POST http://localhost:8000/api/v1/vector/rebuild`

### Outbox Processing Lag

1. Check pending messages: `SELECT COUNT(*) FROM outbox_messages WHERE status = 'pending'`
2. Check OutboxWorker logs: `grep "OutboxWorker" /var/log/audit/app.log`
3. Restart OutboxWorker if stalled
4. Check dead letter queue: `SELECT COUNT(*) FROM outbox_messages WHERE status = 'dead'`
