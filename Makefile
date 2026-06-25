# VAPT Central — dev convenience targets.
# All commands assume host services (PostgreSQL, Redis) are already running.

PYTHON ?= python3
VENV   := backend/.venv
PIP    := $(VENV)/bin/pip
PY     := $(VENV)/bin/python

.PHONY: help install install-backend install-frontend dev migrate makemigrations seed shell clean

help:
	@echo "VAPT Central — make targets:"
	@echo "  make install      Create venv, install backend + frontend deps"
	@echo "  make dev          Start api + worker + beat + web via honcho"
	@echo "  make migrate      Apply Django migrations"
	@echo "  make makemigrations  Generate new Django migrations"
	@echo "  make seed         Run seed fixtures (no-op until later phases)"
	@echo "  make shell        Open Django shell"
	@echo "  make clean        Remove venv + node_modules"

install: install-backend install-frontend

install-backend:
	@test -d $(VENV) || $(PYTHON) -m venv $(VENV)
	$(PIP) install --upgrade pip wheel
	$(PIP) install -e backend

install-frontend:
	npm --prefix frontend install

dev:
	$(VENV)/bin/honcho start

migrate:
	cd backend && ../$(VENV)/bin/python manage.py migrate

makemigrations:
	cd backend && ../$(VENV)/bin/python manage.py makemigrations

seed:
	@echo "No seed fixtures yet — added in later phases."

shell:
	cd backend && ../$(VENV)/bin/python manage.py shell

clean:
	rm -rf $(VENV) frontend/node_modules
