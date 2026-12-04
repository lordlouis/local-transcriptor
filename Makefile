PY ?= python3
.PHONY: test llm deb install install-dev clean

test:
	PYTHONPATH=. $(PY) -m pytest -q tests

llm:
	PYTHONPATH=. $(PY) -m localtranscriptor llm

deb:
	PYTHON=$(PY) packaging/build-deb.sh

install:
	./install.sh

install-dev:
	./install.sh --dev

clean:
	rm -rf build dist *.egg-info
