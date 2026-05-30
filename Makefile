.PHONY: help install run test lint format report clean docker-build docker-run

PYTHON ?= python3
PIP    ?= $(PYTHON) -m pip
STREAMLIT_PORT ?= 8501

help:
	@echo "CryptoChain Analyzer · Makefile targets"
	@echo "  install        install Python dependencies"
	@echo "  run            launch the Streamlit dashboard on port $(STREAMLIT_PORT)"
	@echo "  test           run the pytest suite"
	@echo "  lint           ruff check (read-only)"
	@echo "  format         ruff + black formatting (in-place)"
	@echo "  report         render report/report.tex → report/report.pdf"
	@echo "  docker-build   build the Docker image"
	@echo "  docker-run     run the dashboard in Docker"
	@echo "  clean          remove caches & build artifacts"

install:
	$(PIP) install -r requirements.txt

run:
	$(PYTHON) -m streamlit run app.py --server.port=$(STREAMLIT_PORT) \
		--server.headless=false --browser.gatherUsageStats=false

test:
	$(PYTHON) -m pytest tests/ -v

lint:
	$(PYTHON) -m ruff check . || true

format:
	$(PYTHON) -m ruff check --fix . || true
	$(PYTHON) -m black . || true

report:
	cd report && latexmk -pdf -interaction=nonstopmode report.tex

docker-build:
	docker build -t cryptochain-analyzer:latest .

docker-run:
	docker run --rm -p $(STREAMLIT_PORT):8501 cryptochain-analyzer:latest

clean:
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name .pytest_cache -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name .ruff_cache -exec rm -rf {} + 2>/dev/null || true
	cd report && latexmk -C 2>/dev/null || true
