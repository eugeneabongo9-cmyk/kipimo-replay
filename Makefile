PYTHON ?= python3
.PHONY: demo test verify
demo:
	$(PYTHON) -m kipimo demo

test:
	$(PYTHON) -m unittest discover -s tests -v

verify:
	$(PYTHON) tools/verify.py

.PHONY: native study
native:
	mkdir -p build
	$(CXX) -std=c++17 -O3 -ffp-contract=off -Wall -Wextra -Werror -fPIC -shared native/topk.cpp -o build/libkipimo.so
study: native
	$(PYTHON) -m research.token_ablation
	$(PYTHON) -m research.ranking
	$(PYTHON) -m research.study
	$(PYTHON) -m research.models
	$(PYTHON) -m tools.check_models
	$(PYTHON) -m research.miracl sw
	$(PYTHON) -m research.native sw
	$(PYTHON) -m research.miracl en
	$(PYTHON) -m research.native en
	$(PYTHON) -m research.audit

.PHONY: field
field:
	$(PYTHON) -m research.field_transit
	$(PYTHON) -m research.field_qa
	$(PYTHON) -m research.field_audit

.PHONY: service
service:
	$(PYTHON) -m research.service_day
	$(PYTHON) -m research.service_audit
	$(PYTHON) -m research.boundaries
	cmp build/service-day.json evidence/service-day.json
	cmp build/boundaries.json evidence/boundaries.json
	$(PYTHON) -m tools.parity --archive

.PHONY: confidence
confidence:
	$(PYTHON) -m research.selective_run development
	$(PYTHON) -m research.selective_fit lock
	$(PYTHON) -m research.selective_run challenge --workers 2
	$(PYTHON) -m research.selective_fit evaluate
	$(PYTHON) -m research.pilot --reproduce
	cmp build/selective/selective.json evidence/selective.json
	cmp build/selective/pilot.json evidence/pilot.json
	$(PYTHON) -m research.pilot

.PHONY: afriqa
afriqa:
	$(PYTHON) -m research.afriqa_run predict
	$(PYTHON) -m research.afriqa_run audit
	cmp build/afriqa/afriqa.json evidence/afriqa.json
	$(PYTHON) -m research.afriqa_run local

.PHONY: reader-study
reader-study:
	$(PYTHON) -m research.repair_run predict
	$(PYTHON) -m research.repair_run local
	cmp build/repair-study/reader-repair.json evidence/reader-repair.json
	$(PYTHON) -m research.repair

.PHONY: priority-study
priority-study:
	$(PYTHON) -m research.priority_run predict
	$(PYTHON) -m research.priority_run local
	cmp build/priority/priority.json evidence/priority.json
	$(PYTHON) -m research.priority
