# autowonder-mission-control

Real-time mission control dashboard for the AutoWonder multi-agent delivery platform.

当前为 **W0：契约与骨架**，只包含接口契约、可启动的最小后端、前端路由占位与工程脚本，不包含业务实现。

## 技术栈

- 后端：FastAPI + Uvicorn（Python 3.11+）
- 前端：Vite + React + TypeScript
- 契约：OpenAPI 3（`contracts/openapi.yaml`）
- 数据：SQLite（后续工单接入）

## 目录结构

```
contracts/openapi.yaml   接口契约（health / overview / workitems / dispatches / events SSE）
backend/
  app/main.py            最小可启动的 FastAPI 应用
  tests/                 单元测试（健康检查、契约一致性、占位端点）
frontend/
  src/App.tsx            三个路由占位：/、/workitems/:id、/events
  src/types.ts           与契约对应的 TS 类型
  src/api.ts             API 客户端与 SSE 订阅骨架
docs/architecture.md     架构说明
```

## 快速开始

```bash
make install          # 创建 .venv、安装后端依赖、安装前端依赖
make dev-backend      # 后端 http://localhost:8000
make dev-frontend     # 前端 http://localhost:5173
make test             # 后端 pytest + 前端类型检查与构建
```

前端开发服务器把 `/api` 代理到 `http://localhost:8000`，因此前端代码统一请求 `/api/...`。

## 验收命令

```bash
python -c "import yaml;yaml.safe_load(open('contracts/openapi.yaml'))"
npm --prefix frontend run build
```

## 约定

- 共享文件（`frontend/src/App.tsx`、`frontend/src/api.ts`、`frontend/src/types.ts`、`contracts/`）仅由 W0/W5 修改。
- 不提交任何密钥、token 或环境地址。
