# 数据库说明

PostgreSQL 数据结构由 Alembic 管理。`init/` 只负责首次创建数据库扩展，不在此处重复维护业务表结构。

备份：

```bash
docker compose exec -T database pg_dump -U inventory_app -Fc inventory_control > inventory_control.dump
```

恢复到空库：

```bash
docker compose exec -T database pg_restore -U inventory_app -d inventory_control --clean --if-exists < inventory_control.dump
```

