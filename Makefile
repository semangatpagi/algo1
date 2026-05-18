.PHONY: run test lint typecheck fmt install

PYTHONPATH := src

install:
	uv sync --extra dev

run:
	PYTHONPATH=$(PYTHONPATH) uv run python $(ARGS)

test:
	PYTHONPATH=$(PYTHONPATH) uv run pytest $(ARGS)

lint:
	PYTHONPATH=$(PYTHONPATH) uv run ruff check src/ tests/

fmt:
	PYTHONPATH=$(PYTHONPATH) uv run ruff format src/ tests/

typecheck:
	PYTHONPATH=$(PYTHONPATH) uv run mypy src/algo1
