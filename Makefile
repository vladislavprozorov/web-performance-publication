PYTHON ?= python3
.PHONY: build serve

build:
	$(PYTHON) scripts/prepare.py
	$(PYTHON) -m mkdocs build --strict
	$(PYTHON) scripts/check_site.py

serve: build
	$(PYTHON) -m http.server 8000 --bind 127.0.0.1 --directory site
