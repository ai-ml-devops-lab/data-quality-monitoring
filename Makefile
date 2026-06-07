.PHONY: install test run docs docker-build

install:
	python -m pip install --upgrade pip
	pip install -e '.[dev]'

test:
	ruff check .
	mypy src
	pytest -q --cov=src --cov-report=term-missing

run:
	python -m data_quality_monitoring.cli examples/reference.csv examples/current.csv

docs:
	python -m pdoc --output-directory docs/api data_quality_monitoring

docker-build:
	docker build -t data-quality-monitoring:local .
