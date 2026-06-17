# Deployment Checklist

## Pre-Deployment

- [ ] All CI/CD pipelines pass (GitHub Actions)
- [ ] Python compilation check passes: `python -m compileall app/ -q`
- [ ] TypeScript compilation check passes: `cd frontend && npx tsc --noEmit`
- [ ] All unit tests pass: `pytest tests/ -v`
- [ ] All frontend tests pass: `cd frontend && npx vitest run`
- [ ] Code review approved for all pending PRs
- [ ] Database migrations reviewed and tested in staging
- [ ] Environment variables documented in `.env.example`
- [ ] SSL/TLS certificates valid and renewed if needed
- [ ] DNS records configured correctly
- [ ] Backup of current production database verified
- [ ] Rollback plan reviewed and tested

## Database Migration Steps

- [ ] Stop application service (graceful shutdown)
- [ ] Create database backup: `pg_dump audit_db > backup_$(date +%Y%m%d_%H%M%S).sql`
- [ ] Verify backup integrity: `pg_restore --list backup_file.sql`
- [ ] Run migrations: `alembic upgrade head`
- [ ] Verify migration success: `alembic current`
- [ ] Check migration log for errors
- [ ] Run data integrity checks if applicable

## Cache Warmup

- [ ] Flush old cache: `redis-cli FLUSHDB`
- [ ] Start cache warmup: call `/api/v1/cache/warmup`
- [ ] Verify cache stats: `GET /api/v1/cache/stats`
- [ ] Check L1/L2 hit rates are within expected range
- [ ] Verify Redis connection: `redis-cli ping`
- [ ] Monitor cache memory usage

## Service Startup Verification

- [ ] Start Redis: `systemctl start redis` or `docker start redis`
- [ ] Verify Redis: `redis-cli ping`
- [ ] Start PostgreSQL: `systemctl start postgresql`
- [ ] Verify PostgreSQL: `pg_isready`
- [ ] Start application: `uvicorn app.main:app --host 0.0.0.0 --port 8000`
- [ ] Verify app startup logs for errors
- [ ] Start frontend: `cd frontend && npm run build && nginx -s reload`
- [ ] Start OutboxWorker (if separate process)
- [ ] Start Celery workers: `celery -A app.tasks.celery_config worker -l info`
- [ ] Verify Celery: `celery -A app.tasks.celery_config inspect ping`

## Health Check Verification

- [ ] `GET /api/v1/health` returns 200 with `{"status": "healthy"}`
- [ ] `GET /api/v1/health/ready` returns 200
- [ ] Database connectivity confirmed in health response
- [ ] Redis connectivity confirmed in health response
- [ ] LLM provider health check passes
- [ ] Vector store health check passes

## Post-Deployment Validation

- [ ] Login flow works correctly
- [ ] Create audit project API works
- [ ] Upload evidence API works
- [ ] Knowledge search API works
- [ ] Report generation API works
- [ ] Frontend loads without errors
- [ ] WebSocket/SSE connections established
- [ ] Check application logs for errors: `tail -f /var/log/audit/app.log`
- [ ] Verify Prometheus metrics are being collected
- [ ] Verify Grafana dashboards are showing data
- [ ] Check alert rules are active

## Rollback Procedure

1. **Stop the current application**: `systemctl stop audit-app`
2. **Restore database**: `psql audit_db < backup_FILE.sql`
3. **Downgrade migrations**: `alembic downgrade -1`
4. **Deploy previous version**: `git checkout PREVIOUS_TAG && docker-compose up -d`
5. **Flush cache**: `redis-cli FLUSHDB`
6. **Restart services**: `systemctl start audit-app`
7. **Verify health**: `curl http://localhost:8000/api/v1/health`
8. **Monitor for 15 minutes** after rollback
9. **Notify stakeholders** of rollback and reason
