PY ?= .venv/bin/python

.PHONY: setup all test site serve
setup:
	python3 -m venv .venv && $(PY) -m pip install -r requirements.txt
all:
	$(PY) run_all.py
test:
	$(PY) -m pytest -q tests
site:
	$(PY) src/figures.py && $(PY) src/export_site.py
serve:
	cd docs && python3 -m http.server 8000
