.PHONY: setup lint typecheck test run-eval report db-up db-down

setup:
	@command -v uv >/dev/null 2>&1 || { \
		echo "uv is not installed. Install it with:"; \
		echo "  curl -LsSf https://astral.sh/uv/install.sh | sh"; \
		exit 1; \
	}
	uv python pin 3.11
	uv sync --frozen --all-groups

lint:
	uv run ruff check .
	uv run ruff format --check .

typecheck:
	uv run mypy --strict src tests

test:
	uv run pytest -q

run-eval:
	@test -n "$(CONFIG)" || { echo "CONFIG=configs/experiments/<file>.yaml is required"; exit 2; }
	uv run python -m sweagent_lab.eval --config "$(CONFIG)"

report:
	@test -n "$(CONFIG)" || { echo "CONFIG=configs/experiments/<file>.yaml is required"; exit 2; }
	uv run python -m sweagent_lab.analysis --config "$(CONFIG)"

db-up:
	docker compose up -d postgres

db-down:
	docker compose down
