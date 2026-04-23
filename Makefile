.PHONY: all venv run test test-only perf clean

all: venv

venv: .venv/bin/python
.venv/bin/python:
	python3 -m venv .venv
	.venv/bin/pip install -e .

run: venv
	.venv/bin/python dig_dug.py

test: venv
	.venv/bin/python -m tests.qa

# Pattern subset: make test-only PAT=pump
test-only: venv
	.venv/bin/python -m tests.qa $(PAT)

clean:
	rm -rf __pycache__ */__pycache__ tests/out/*.svg
