.PHONY: install load reset serve dev query lint clean help

install:
	uv sync

load:
	uv run python main.py load

reset:
	uv run python main.py load --reset

serve:
	uv run python main.py serve

dev:
	uv run python main.py serve --reload

query:
	@read -p "Enter query: " q && uv run python main.py query "$$q" --raw

query-cypher:
	@read -p "Enter Cypher: " q && uv run python main.py query --cypher --raw "$$q"

lint:
	uv run python -m py_compile main.py
	uv run python -m py_compile src/config.py
	uv run python -m py_compile src/models.py
	uv run python -m py_compile src/parsers/act_parser.py
	uv run python -m py_compile src/parsers/amendment_parser.py
	uv run python -m py_compile src/graph/connection.py
	uv run python -m py_compile src/graph/schema.py
	uv run python -m py_compile src/graph/loader.py
	uv run python -m py_compile src/api/app.py
	uv run python -m py_compile src/api/routes.py
	uv run python -m py_compile src/api/cypher_generator.py

clean:
	find . -type d -name __pycache__ -exec rm -rf {} +
	find . -type f -name "*.pyc" -delete

help:
	@echo "Usage:"
	@echo "  make install       Install dependencies"
	@echo "  make load          Parse data and load into Neo4j"
	@echo "  make reset         Drop all data and reload"
	@echo "  make serve         Start the API server"
	@echo "  make dev           Start the API server with auto-reload"
	@echo "  make query         Run a natural language query (interactive)"
	@echo "  make query-cypher  Run a raw Cypher query (interactive)"
	@echo "  make lint          Compile-check all Python files"
	@echo "  make clean         Remove __pycache__ and .pyc files"
