COMPOSE ?= docker compose
PYTHON ?= $(if $(wildcard .venv/bin/python),.venv/bin/python,python3)

.PHONY: up down logs mcp model test typecheck snapshot check-public

up:
	$(COMPOSE) up --build -d

# 保留 volume（資料與模型）。
down:
	$(COMPOSE) --profile tools down

logs:
	$(COMPOSE) logs -f

# 不回顯指令：stdout 保留給 MCP 協定。
mcp:
	@$(COMPOSE) --profile tools run --rm -T mcp

# 預先下載重排序模型到 model-cache volume。
model:
	$(COMPOSE) run --rm api python -m app.download_model

# 以下目標使用本機的 Python 與 Node.js 環境。
test:
	$(PYTHON) -m pytest backend/tests

typecheck:
	cd frontend && npx tsc --noEmit

snapshot:
	$(PYTHON) -m mcp_server.snapshot

check-public:
	$(PYTHON) scripts/check_public.py
