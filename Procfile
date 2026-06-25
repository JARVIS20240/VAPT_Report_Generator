api: cd backend && .venv/bin/python manage.py runserver 127.0.0.1:8000
worker: cd backend && .venv/bin/celery -A vapt_central worker -l info
beat: cd backend && .venv/bin/celery -A vapt_central beat -l info
web: npm --prefix frontend run dev
