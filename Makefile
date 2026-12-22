TOPO := clab/topology.clab.yml

.PHONY: image generate deploy destroy test test-offline apply

image:
	docker build -t retea-companie/router:latest images/router

generate:
	python3 scripts/generate.py

deploy: generate
	sudo containerlab deploy -t $(TOPO) --reconfigure

destroy:
	sudo containerlab destroy -t $(TOPO) --cleanup

apply: generate
	python3 scripts/apply.py

test-offline:
	python3 -m pytest -m "not lab" -v

test:
	python3 -m pytest -v
