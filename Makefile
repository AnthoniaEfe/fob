.PHONY: setup lint typecheck test test-docker run-eval run-baseline report freeze-subset db-up db-down migrate serve-api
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
	uv run pytest -q -m "not network and not docker and not live and not services"

test-docker:
	uv run pytest -q -m docker

run-eval:
	@test -n "$(CONFIG)" || { echo "CONFIG=configs/experiments/<file>.yaml is required"; exit 2; }
	uv run python -m sweagent_lab.eval --config "$(CONFIG)" \
		$(if $(MODE),--mode "$(MODE)",) \
		$(if $(INSTANCES_JSON),--instances-json "$(INSTANCES_JSON)",) \
		$(if $(RECORDER),--recorder "$(RECORDER)",) \
		$(if $(MAX_WORKERS),--max-workers "$(MAX_WORKERS)",) \
		$(if $(SEED),--seed "$(SEED)",)

run-baseline:
	@test -n "$(CONFIG)" || { echo "CONFIG=configs/experiments/<file>.yaml is required"; exit 2; }
	@seeds="$(or $(SEEDS),0 1 2)"; \
	for s in $$seeds; do \
		echo "=== baseline seed $$s ==="; \
		$(MAKE) run-eval CONFIG="$(CONFIG)" SEED="$$s" \
			MODE="$(MODE)" INSTANCES_JSON="$(INSTANCES_JSON)" \
			RECORDER="$(RECORDER)" MAX_WORKERS="$(MAX_WORKERS)" || exit $$?; \
	done

report:
	@test -n "$(CONFIG)" || { echo "CONFIG=configs/experiments/<file>.yaml is required"; exit 2; }
	uv run python -m sweagent_lab.analysis --config "$(CONFIG)" \
		$(if $(REPORT_MD),--report-md "$(REPORT_MD)",) \
		$(if $(REPORT_JSON),--report-json "$(REPORT_JSON)",) \
		$(if $(FAILURES_CSV),--failures-csv "$(FAILURES_CSV)",) \
		$(if $(RECORDER),--recorder "$(RECORDER)",)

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

migrate:
	uv run alembic upgrade head

serve-api:
	uv run python -m sweagent_lab.api --host "$(or $(HOST),127.0.0.1)" --port "$(or $(PORT),8000)"
