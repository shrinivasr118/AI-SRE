SHOPLAB_REPO ?= https://github.com/shrinivasr118/shoplab.git
.PHONY: setup lint fmt type test smoke check up down eval-test

setup:
	uv sync && uv run pre-commit install

lint:
	uv run ruff check .

fmt:
	uv run ruff format .

type:
	uv run mypy contracts eval

test:
	uv run pytest -q -m "not smoke"

smoke:
	uv run pytest -v -m smoke

check: lint type test

up:
	docker compose -f infra/compose.observability.yml up -d

down:
	docker compose -f infra/compose.observability.yml down

eval-test:
	@if git ls-files --error-unmatch results/test_run.lock >/dev/null 2>&1; then \
		echo "ERROR: results/test_run.lock is already committed; test split is locked."; \
		exit 1; \
	fi
	@mkdir -p results
	@echo "Running locked test-split evaluation..."
	@date -u +"%Y-%m-%dT%H:%M:%SZ" > results/test_run.lock
	@echo "Wrote results/test_run.lock (commit this file after a valid test-split run)."

.PHONY: bootstrap
bootstrap:
	@if [ -d shoplab/.git ]; then \
		echo "shoplab/ already exists; skipping clone."; \
	elif [ -e shoplab ]; then \
		echo "ERROR: shoplab exists but is not a git repo." >&2; \
		exit 1; \
	else \
		git clone "$(SHOPLAB_REPO)" shoplab; \
	fi
