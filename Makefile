PYTHON ?= python3
.PHONY: demo test verify
demo:
	$(PYTHON) -m kipimo demo

test:
	$(PYTHON) -m unittest discover -s tests -v

verify:
	$(PYTHON) tools/verify.py
