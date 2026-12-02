.PHONY: help up down logs db-up migrate lint typecheck test test-backend test-frontend eval

help:
	@echo "DocuCite Make Targets:"
	@echo "  make up             Start full stack (Postgres+pgvector, Backend, Frontend) via Docker Compose"
	@echo "  make down           Stop Docker Compose services"
	@echo "  make db-up          Start only PostgreSQL + pgvector container"
	@echo "  make migrate        Run Alembic database migrations to head"
	@echo "  make lint           Run backend (ruff) and frontend (eslint) linters"
	@echo "  make typecheck      Run backend (mypy) and frontend (tsc) type checks"
	@echo "  make test           Run backend (pytest) and frontend (vitest) test suites"
	@echo "  make eval           Run RAG evaluation benchmark suite -> eval/RESULTS.md (Phase 6)"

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

eval:
	@echo "Evaluation benchmark runner is scheduled for Phase 6 (see eval/README.md)."
