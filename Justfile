default: 
  uv run manage.py runserver 0.0.0.0:8002

static: 
  uv run manage.py collectstatic

test:
  uv run pytest
  
check:
  uv run manage.py check
  uv run ruff check .

lint:
  uv run ruff check .

format:
  uv run ruff format .

makemigrations APP:
  uv run manage.py makemigrations {{APP}}

migrate APP:
  uv run manage.py migrate {{APP}}

# Deployment commands
deploy BRANCH="":
  ./scripts/deploy.sh {{BRANCH}}

setup:
  ./scripts/setup.sh

# Docker development commands
docker-build:
  docker compose build

docker-up:
  docker compose up -d

docker-down:
  docker compose down

docker-logs:
  docker compose logs -f

# Production helpers
docker-shell:
  docker compose exec web bash

docker-manage CMD:
  docker compose exec web uv run python manage.py {{CMD}}
