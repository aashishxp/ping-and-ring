# Makefile for ping-and-ring (cross-platform)

# Package runner and Python source directories checked by Ruff
UV ?= uv
PYTHON_DIRS := src tests scripts

# Run `help` when `make` is invoked without arguments
.DEFAULT_GOAL := help
.PHONY: help sync lint lint-fix format test check pre-commit run studio graph clean

help:
	@echo "Targets: sync, lint, lint-fix, format, test, check, pre-commit, run, studio, graph, clean"

# --- Environment ---

# Install and synchronize dependencies from pyproject.toml / uv.lock
sync:
	$(UV) sync

# --- Code Quality & Testing ---

# Check code style and import sorting
lint:
	$(UV) run ruff check $(PYTHON_DIRS)

# Auto-fix lint issues (e.g., import sorting)
lint-fix:
	$(UV) run ruff check --fix $(PYTHON_DIRS)

# Format Python files in place
format:
	$(UV) run ruff format $(PYTHON_DIRS)

# Run the pytest suite
test:
	$(UV) run pytest -v

# Run all lint and test checks together
check: lint test

# Run configured pre-commit hooks across the repository
pre-commit:
	$(UV) run pre-commit run --all-files

# --- Application Entrypoints ---

# Start the interactive CLI chat loop
run:
	$(UV) run python -m ping_and_ring.main

# Launch LangGraph Studio dev server
studio:
	$(UV) run langgraph dev

# Regenerate agent_graph.{mmd,png} and sync Mermaid diagram in README.md
graph:
	$(UV) run python scripts/generate_agent_graph.py

# --- Cleanup ---

# Remove local test, lint, and build caches (cross-platform via Python)
clean:
	$(UV) run python -c "import pathlib, shutil; [shutil.rmtree(p, ignore_errors=True) for p in ('.pytest_cache', '.ruff_cache', 'dist', 'build') if pathlib.Path(p).exists()]"
