# Worchestra

## Локальный запуск

Откройте два терминала в корне проекта.

### 1. Бэкенд (Python 3.13)

```bash
python3.13 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m uvicorn src.api.main:app --reload
```

### 2. Фронтенд (Node.js 22.22.0+)

Python-окружение в этом терминале активировать не нужно.

```bash
cd frontend
nvm install 22
npm ci
npm run dev
```

[Интерфейс](http://localhost:5173) · [Swagger](http://localhost:8000/docs)

[Пример workflow в YAML](examples/reports/workflow.yaml)
