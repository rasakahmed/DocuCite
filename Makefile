.PHONY: help up down logs db-up migrate lint typecheck test test-backend test-frontend test-e2e eval

help:
	@echo "DocuCite Make Targets:"
	@echo "  make up             Start full stack (Postgres+pgvector, Backend, Frontend) via Docker Compose"
	@echo "  make down           Stop Docker Compose services"
	@echo "  make db-up          Start only PostgreSQL + pgvector container"
	@echo "  make migrate        Run Alembic database migrations to head"
	@echo "  make lint           Run backend (ruff) and frontend (eslint) linters"
	@echo "  make typecheck      Run backend (mypy) and frontend (tsc) type checks"
	@echo "  make test           Run backend (pytest) and frontend (vitest) test suites"
	@echo "  make test-e2e       Run Playwright end-to-end RAG test against localhost:3000"
	@echo "  make eval           Run RAG evaluation benchmark suite -> eval/RESULTS.md"

up:
	docker compose up --build -d

down:
	docker compose down

logs:
	docker compose logs -f

db-up:
	docker compose up -d db

migrate:
	cd backend && alembic upgrade head

lint:
	cd backend && ruff check .
	cd frontend && npm run lint

typecheck:
	cd backend && mypy app tests
	cd frontend && npm run typecheck

test-backend:
	cd backend && pytest -v

test-frontend:
	cd frontend && npm run test

test: test-backend test-frontend

test-e2e:
	cd frontend && npm run test:e2e

eval:
	python eval/benchmarks/run_eval.py
