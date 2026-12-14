.PHONY: install indexar perguntar avaliar comparar api test lint fmt limpar

install:
	pip install -e ".[dev]"

indexar:
	python scripts/indexar.py

perguntar:
	python scripts/perguntar.py "cabe repactuacao quando a convencao coletiva e nova?"

avaliar:
	python scripts/avaliar.py

comparar:
	python scripts/comparar_conjuntos.py

api:
	uvicorn parecer.api.main:app --reload --port 8000

test:
	pytest -q --cov=parecer --cov-report=term-missing

lint:
	ruff check src tests scripts && mypy src

fmt:
	ruff format src tests scripts && ruff check --fix src tests scripts

limpar:
	rm -rf dados/* && touch dados/.gitkeep
