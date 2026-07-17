# Excel 模板

容器首次启动时会根据 `config/rules-v1.json` 生成正式上传模板及 `定义表.xlsx`。执行：

```bash
docker compose run --rm backend python scripts/generate_templates.py --output /app/templates
```

模板只包含字段和说明，不包含虚构业务数据。

