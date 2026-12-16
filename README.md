BOZHE DAI NAM SIL

## Python-окружения для jobs

Создай venv и установи в него зависимости скрипта. Перед запуском API укажи абсолютный путь к каталогу venv через `WORCHESTRA_VIRTUALENVS`.

```bash
python -m venv "$PWD/.venv-jobs"
export WORCHESTRA_VIRTUALENVS="{\"demo\":\"$PWD/.venv-jobs\"}"
python -m uvicorn src.api.main:app
```

В YAML укажи имя окружения у нужной задачи.

```yaml
name: demo-workflow
jobs:
  hello:
    src: hello.py
    virtualenv: demo
```

Для `jobs` в виде списка используется поле `environmentRef`. Задача без окружения запускается с Python, на котором работает API. Неизвестное имя или отсутствующий интерпретатор приводят к ошибке этой задачи. Зависимости устанавливаются в venv при его настройке.
