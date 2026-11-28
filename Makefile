# Convenience wrappers. Everything here is a plain `docker compose` command;
# the README documents the raw form so nothing depends on make being installed.
.PHONY: up down logs migrate seed test lint er shell psql

up:        ; docker compose up -d --build
down:      ; docker compose down
logs:      ; docker compose logs -f api worker beat
migrate:   ; docker compose exec api python manage.py migrate
seed:      ; docker compose exec api python manage.py seed_demo
test:      ; docker compose exec api pytest -v
lint:      ; docker compose exec api ruff check . && docker compose exec api ruff format --check .
er:        ; docker compose exec api python manage.py graph_models -a -g -o docs/er-diagram.png
shell:     ; docker compose exec api python manage.py shell
psql:      ; docker compose exec db psql -U uwcpl -d uwcpl
