# Knox Dev — Production Grade Deployment Tool

A zero-dependency, terminal-native Python deployment tool for projects configured with `.server/config.yaml`.

---

## Quick Start

```bash
# Install the tool's own dependency
pip install -r requirements.txt

# Run the tool
python main.py
```

---

## How It Works

When you run `python main.py`, the tool guides you through a 10-stage deployment pipeline:

| Stage | Description |
|-------|-------------|
| 1 | Ask for the project path |
| 2 | Find and parse `.server/config.yaml` |
| 3 | Show config summary and confirm |
| 4 | Copy all files to `.builds/<PROJECT_NAME>/` (respecting `IGNORE_FILE`) |
| 5 | Create a Python virtual environment (`.builds/<PROJECT_NAME>/.venv`) |
| 6 | Install requirements (`BUILD.requirements_file`) |
| 7 | Apply `ENV` variables from config |
| 8 | Run `LIFECYCLE.pre_start_commands` (e.g. migrate, collectstatic) |
| 9 | Generate `nginx.conf` from `NGINX` block |
| 10 | Start the ASGI/WSGI server (`PROCESS.manager`) |

---

## `.server/config.yaml` Reference

```yaml
PROJECT_NAME: "MyProject"

APP:
  framework: "django"
  entrypoint: "manage.py"
  interface: "asgi"           # asgi | wsgi
  application: "config.asgi:application"

ENV:
  DJANGO_SETTINGS_MODULE: "config.settings.prod"
  SECRET_KEY: "${SECRET_KEY}"   # resolved from OS environment
  DEBUG: false

BUILD:
  requirements_file: ".requirements/all.txt"

RUNTIME:
  host: "127.0.0.1"
  port: 8000

PROCESS:
  manager: "gunicorn"           # gunicorn | uvicorn | daphne
  worker_type: "uvicorn.workers.UvicornWorker"
  worker_count: 3
  threads: 2
  timeout_seconds: 120

NGINX:
  domain: "myapp.example.com"
  load_balancer:
    method: "least_conn"        # least_conn | ip_hash | round_robin
    upstreams:
      - "127.0.0.1:8001"
      - "127.0.0.1:8002"

PATHS:
  static_dir: "/static"
  media_dir: "/media"

LIFECYCLE:
  pre_start_commands:
    - "python manage.py migrate"
    - "python manage.py collectstatic --noinput"

HEALTH:
  endpoint: "/health/"
  interval_seconds: 10
  timeout_seconds: 2

IGNORE_FILE: ".server/ignore.txt"    # path relative to project root
```

---

## IGNORE_FILE Format

The file referenced by `IGNORE_FILE` uses a simple line-by-line format:

```
# Comments are ignored
node_modules
*.log
.env
dist/
```

The tool also automatically ignores: `.git`, `.venv`, `__pycache__`, `*.pyc`, and `.server/config.yaml` itself.

---

## Directory Layout

```
dev/
├── main.py              ← Entry point
├── requirements.txt     ← Tool dependencies (just PyYAML)
├── README.md
├── tools/
│   ├── __init__.py
│   ├── cli.py           ← Deployment pipeline orchestrator
│   ├── config.py        ← .server/config.yaml parser & validator
│   ├── builder.py       ← File copy with ignore support
│   ├── environment.py   ← Venv, pip, lifecycle commands
│   ├── process.py       ← Server startup & nginx config
│   └── console.py       ← Terminal UI (colors, prompts, spinners)
└── .builds/
    └── <PROJECT_NAME>/  ← Build output (created automatically)
```
