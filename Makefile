# Convenience targets. Each recipe activates the local .venv.
# Typical flow:  make install  ->  make up  ->  make seed  ->  make tui
.PHONY: help install up down seed tui generate test all screenshot

VENV := . .venv/bin/activate &&

help:           ## list targets
	@grep -E '^[a-z]+:.*##' $(MAKEFILE_LIST) | sed 's/:.*##/\t/'

install:        ## create .venv (if missing) and install the project
	test -d .venv || python3 -m venv .venv
	$(VENV) pip install -e .

up:             ## start ClickHouse
	docker compose up -d

down:           ## stop all containers
	docker compose down

seed:           ## create schema and load seed data
	$(VENV) python -m app.db

tui:            ## launch the playground TUI (needs ClickHouse up)
	$(VENV) python -m app.playground

generate:       ## write datasets/silver_candidates.yaml from the kept session
	$(VENV) python -m app.playground --generate

test:           ## run both eval suites (gates on thresholds)
	$(VENV) pytest -v -s

all:            ## build + seed + run suites end to end in Docker
	docker compose --profile all up --build --abort-on-container-exit
