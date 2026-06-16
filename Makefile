.PHONY: up db-up db-down install migrate dev test

up:
	docker compose up --build

db-up:
	docker compose up -d postgres

db-down:
	docker compose down

install:
	python -m pip install -r requirements.txt

migrate:
	alembic upgrade head

dev:
	uvicorn app.main:app --reload --host 127.0.0.1 --port 8000

test:
	pytest
