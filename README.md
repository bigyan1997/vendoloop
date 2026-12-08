# Vendoloop

Wholesale ordering, on a loop. Multi-tenant B2B ordering for Australian food wholesalers.
Product, architecture and design notes are kept privately by the team.

| Part | Stack | Local port |
|---|---|---|
| `backend/` | Python 3.12, Django 5.2, Django REST Framework | 8001 |
| `frontend/` | React + Vite (JavaScript), Tailwind CSS v4 | 5174 |
| Database | PostgreSQL 16 in Docker | 5433 |

The ports avoid the defaults (8000 / 5173 / 5432) so Vendoloop can run next to other projects.

---

## First-time setup

### 1. Database (Docker)

```bash
docker run -d --name vendoloop-db --restart unless-stopped \
  -e POSTGRES_USER=vendoloop -e POSTGRES_PASSWORD=vendoloop -e POSTGRES_DB=vendoloop \
  -p 5433:5432 -v vendoloop-pgdata:/var/lib/postgresql/data postgres:16
```

After that it starts by itself. If it's stopped: `docker start vendoloop-db`.

Redis (background jobs: regular orders and cutoff locks). Port 6380, because 6379 is used by
another project:

```bash
docker run -d --name vendoloop-redis --restart unless-stopped -p 127.0.0.1:6380:6379 redis:7-alpine
```

### 2. Backend (inside the virtual environment)

All Python packages live in `backend/.venv`, never system-wide.

```bash
cd backend
virtualenv -p python3.12 .venv       # once (python3.12 -m venv needs the python3.12-venv apt package)
source .venv/bin/activate            # every new terminal; your prompt shows (.venv)
pip install -r requirements-dev.txt
cp .env.example .env                 # then put a real DJANGO_SECRET_KEY in .env
python manage.py migrate
```

### 3. Frontend

npm packages live in `frontend/node_modules` (the JavaScript version of a virtual environment).

```bash
cd frontend
npm install
```

---

## Every day

Two terminals (four with background jobs):

```bash
# Terminal 1: API
cd backend && source .venv/bin/activate
python manage.py runserver 8001
```

```bash
# Terminal 2: frontend
cd frontend
npm run dev
```

Background jobs (only needed when you want regular orders made and orders locked at cutoff):

```bash
# Terminal 3: worker (does the jobs)
cd backend && source .venv/bin/activate
celery -A config worker -l info
```

```bash
# Terminal 4: beat (starts the jobs on time: 1:00 am and every 5 minutes)
cd backend && source .venv/bin/activate
celery -A config beat -l info
```

Or make regular orders once, by hand: `python manage.py generate_standing_orders`.

Open http://localhost:5174. The page shows "API status: ok" when everything is connected.
Vite forwards `/api/*` to Django on 8001, the same way Vercel will forward it to Railway in production.

### Trying it as a wholesaler

Each wholesaler is a subdomain. Create one, then open its address:

```bash
cd backend && source .venv/bin/activate
python manage.py create_tenant northside "Northside Provisions" --brand-color "#2F6B3A" \
  --owner-email you@example.com --owner-name "Your Name"
```

The command prints a one-time link for the owner to set a password.
http://northside.localhost:5174 is now Northside's site (Chrome and Firefox handle `*.localhost`
automatically). http://localhost:5174 is Vendoloop's own site.

## Checks (run inside the venv)

```bash
cd backend && source .venv/bin/activate
pytest                # tests
ruff check .          # lint
black .               # format
bandit -q -c pyproject.toml -r .   # security lint
pip-audit             # known vulnerabilities in installed packages
```

```bash
cd frontend
npm run lint
npm run build
```

GitHub runs all of these, plus Django's production `check --deploy` and `npm audit`, on every
push (see [docs/security.md](docs/security.md)).

More detail on how things work is in [docs/](docs/README.md).

## Useful URLs

- http://localhost:5174 — React app
- http://localhost:8001/api/v1/health — API health check
- http://northside.localhost:5174/api/v1/tenant-config — a wholesaler's branding and plan features
- http://localhost:8001/django-admin/ — Django's built-in admin (platform staff only;
  create a login with `python manage.py createsuperuser`)
