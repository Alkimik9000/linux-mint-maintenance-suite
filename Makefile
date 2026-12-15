.PHONY: test check lint-syntax dry-run-help

PYTHON ?= python3

test:
	$(PYTHON) -m unittest discover -s tests -v

check: test lint-syntax

lint-syntax:
	$(PYTHON) -m compileall -q mint_maintainer tests
	bash -n mint-maintainer.sh

dry-run-help:
	$(PYTHON) -m mint_maintainer --help
