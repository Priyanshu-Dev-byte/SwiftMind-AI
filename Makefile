.PHONY: up down build test lint bench failover logs clean

up:
	docker compose up --build -d

down:
	docker compose down

build:
	docker compose build

test:
	cd backend && pytest -m "not integration" -v

test-integration:
	cd backend && pytest -m integration -v

lint:
	cd backend && ruff check app tests

bench:
	python scripts/benchmark.py --questions 50 --provider mock

failover:
	python scripts/test_qdrant_failover.py

logs:
	docker compose logs -f --tail=100

clean:
	docker compose down -v --remove-orphans
