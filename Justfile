default: 
  uv run manage.py runserver

static: 
  uv run manage.py collectstatic

test:
  uv run pytest
  
check:
  uv run manage.py check

makemigrations APP:
  uv run manage.py makemigrations {{APP}}

migrate APP:
  uv run manage.py migrate {{APP}}
