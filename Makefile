SHELL := /bin/bash

.PHONY: setup dev services install test lint

## make setup: prepara tudo na primeira vez (backend/.env, bancos, dependências e tabelas)
setup:
	@[ -f backend/.env ] || cp backend/.env.example backend/.env
	@$(MAKE) --no-print-directory services install
	@cd backend && $(MAKE) --no-print-directory migrate-up
	@echo "Pronto. Preencha OPENCODE_API_KEY em backend/.env e rode: make dev"

## make dev: sobe Postgres/Redis, API (:3100) e frontend (:5180). Ctrl+C para tudo.
dev: services install
	@for p in 3100 5180; do \
	  if ss -ltn "sport = :$$p" | grep -q LISTEN; then \
	    echo "Porta $$p já está em uso. Pare o processo antigo (ex: ss -ltnp | grep :$$p) e rode de novo."; exit 1; \
	  fi; \
	done
	@cd backend && $(MAKE) --no-print-directory migrate-up
	@echo "API: http://localhost:3100/api/health | Front: http://localhost:5180 | Ctrl+C para parar"
	@trap 'trap - INT TERM EXIT; kill 0 2>/dev/null' INT TERM EXIT; \
	( cd backend && $(MAKE) --no-print-directory run ) & \
	( cd frontend && npm run dev ) & \
	wait -n

## make services: liga o Postgres e o Redis do docker-compose.yml e espera responderem
services:
	@docker compose up -d --wait

## make install: instala dependências do frontend se faltarem
install:
	@[ -d frontend/node_modules ] || ( cd frontend && npm install )

## make lint: lint e tipos do backend e do frontend
lint: install
	cd backend && $(MAKE) --no-print-directory lint
	cd frontend && npm run lint && npm run typecheck

## make test: testes do backend e do frontend
test: services install
	cd backend && $(MAKE) --no-print-directory test
	cd frontend && npm test
