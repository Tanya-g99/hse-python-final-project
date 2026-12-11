# Интернет-магазин

Бэкенд магазина. Сейчас сервис только запускается и отвечает, что он жив. Redis поднимается рядом, код его пока не вызывает.

## Запуск

Нужны Docker и Docker Compose.

```bash
docker compose up --build
```

Сервис: http://127.0.0.1:8000  
Документация: http://127.0.0.1:8000/docs  
Проверка: http://127.0.0.1:8000/health

Остановка:

```bash
docker compose down
```

## Тесты

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pytest
```
