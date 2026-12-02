# 架构说明

## 目标

Mission Control 以只读方式观测 AutoWonder 平台：实时展示执行器、Agent、工单、派发与事件流。W0 只建立契约和工程骨架，业务在后续工单中按模块填充。

## 分层

```
┌─────────────────────────────┐
│ frontend (Vite + React + TS)│
│  /              总览         │
│  /workitems/:id 工单详情     │
│  /events        SSE 事件流   │
└──────────────┬──────────────┘
               │ /api（dev 经 Vite 代理）
┌──────────────▼──────────────┐
│ backend (FastAPI)           │
│  /api/health                │
│  /api/overview              │
│  /api/workitems/{id}        │
│  /api/dispatches            │
│  /api/events/stream  (SSE)  │
└──────────────┬──────────────┘
               │
┌──────────────▼──────────────┐
│ SQLite + AutoWonder 平台 API │
│ （后续工单接入）              │
└─────────────────────────────┘
```

## 契约优先

`contracts/openapi.yaml` 是前后端的唯一事实来源：

- `Overview` 固定包含 `generatedAt`、`platform{reachable,latencyMs}`、`executors`、`agents`、`workitems`、`kpis`。
- 错误响应统一为 `{error, detail?}`。
- SSE 端点的媒体类型为 `text/event-stream`，事件以 `event: <type>` + `data: <json>` 传输。

`frontend/src/types.ts` 与之逐项对应；后端单元测试会解析契约并断言关键路径与必填字段，避免契约漂移。

## 运行时数据流

1. 前端首屏请求 `/api/overview` 获取聚合快照。
2. 前端通过 `EventSource` 订阅 `/api/events/stream`，增量刷新快照。
3. 工单详情页请求 `/api/workitems/{id}`；派发列表请求 `/api/dispatches`。
4. 后端聚合 AutoWonder 平台数据并落库 SQLite，平台不可达时返回降级快照。

## W0 边界

- 业务端点返回 `501 not_implemented`，仅 `/api/health` 可用。
- 前端仅提供路由占位和类型/客户端骨架，不渲染真实数据。
- 数据库、鉴权、截图流水线在后续工单实现。

## 工程约束

- 只修改工单列出的路径；共享文件由 W0/W5 负责。
- 不提交密钥、token、IP 或环境地址。
- `make test` 覆盖后端单测与前端构建，作为本地质量门槛。
