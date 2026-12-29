.PHONY: install up down reset smoke test oracle lock-services

install:
	python3 -m pip install -e ".[dev]"
	python3 -m playwright install chromium

up:
	docker compose up --build

down:
	docker compose down --volumes

reset:
	node scripts/reset-stack.mjs

smoke:
	node scripts/smoke-test.mjs

test:
	python3 -m pytest

oracle:
	python3 -m admin_gym.runner --oracle --tasks ad01,vat,ico

lock-services:
	npm run lock:services
