.PHONY: install backend frontend test-backend typecheck-frontend build-frontend

install:
	cd backend && python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
	cd frontend && npm ci

backend:
	cd backend && ./run.sh

frontend:
	cd frontend && npm run dev

# 层位关系定位：领域逻辑全流程（独立临时库，不污染开发库）
test-backend:
	cd backend && .venv/bin/python tests/test_stratum_positioning.py

# 前端类型检查与生产构建
typecheck-frontend:
	cd frontend && npm run typecheck

build-frontend:
	cd frontend && npm run build
