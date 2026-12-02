PYTHON ?= python3
VENV ?= .venv
PY := $(VENV)/bin/python
PIP := $(VENV)/bin/pip
UVICORN := $(VENV)/bin/uvicorn

.PHONY: help install dev dev-backend dev-frontend test test-backend test-frontend start shots clean

help: ## 列出可用目标
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "%-16s %s\n", $$1, $$2}'

$(PY):
	$(PYTHON) -m venv $(VENV)

install: $(PY) ## 安装前后端依赖
	$(PIP) install -r backend/requirements.txt
	npm --prefix frontend install

dev: ## 说明如何同时启动前后端
	@echo "Run 'make dev-backend' and 'make dev-frontend' in two terminals."

dev-backend: $(PY) ## 启动后端开发服务器
	cd backend && ../$(UVICORN) app.main:app --reload --port 8000

dev-frontend: ## 启动前端开发服务器
	npm --prefix frontend run dev

test: test-backend test-frontend ## 运行全部测试

test-backend: $(PY) ## 后端单元测试
	cd backend && ../$(PY) -m pytest

test-frontend: ## 前端类型检查与构建
	npm --prefix frontend run build

start: $(PY) ## 启动后端服务
	cd backend && ../$(UVICORN) app.main:app --port 8000

shots: ## 截图任务占位（后续工单接入）
	@echo "Screenshot capture is wired up in a later workitem."

clean: ## 清理本地构建产物
	rm -rf frontend/dist frontend/node_modules .venv
	find backend -type d -name __pycache__ -prune -exec rm -rf {} +
