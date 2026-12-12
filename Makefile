.PHONY: setup lint typecheck test test-docker run-eval report freeze-subset db-up db-down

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
	uv run pytest -q -m "not network and not docker and not live"

test-docker:
	uv run pytest -q -m docker

run-eval:
	@test -n "$(CONFIG)" || { echo "CONFIG=configs/experiments/<file>.yaml is required"; exit 2; }
	uv run python -m sweagent_lab.eval --config "$(CONFIG)"

report:
	@test -n "$(CONFIG)" || { echo "CONFIG=configs/experiments/<file>.yaml is required"; exit 2; }
	uv run python -m sweagent_lab.analysis --config "$(CONFIG)"

freeze-subset:
	@test -n "$(DATASET)" || { echo "DATASET=swebench_lite|swebench_verified is required"; exit 2; }
	@test -n "$(SEED)" || { echo "SEED=<int> is required"; exit 2; }
	@test -n "$(SIZE)" || { echo "SIZE=<int> is required"; exit 2; }
	@test -n "$(OUT)" || { echo "OUT=path/to/output.yaml is required"; exit 2; }
	uv run python -m sweagent_lab.data freeze \
		--dataset "$(DATASET)" \
		--seed "$(SEED)" \
		--size "$(SIZE)" \
		--out "$(OUT)" \
		$(if $(SKELETON),--skeleton,) \
		$(if $(CACHE_DIR),--cache-dir "$(CACHE_DIR)",)

db-up:
	docker compose up -d postgres

db-down:
	docker compose down
