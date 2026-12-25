# Lazur

Ассистент для обратной связи по лабораторным работам. Веб-интерфейс и API используют общую SQLite и один воркер проверки.

## Документация и аналитика

Ссылка на артефакты аналитика (изучение конкурентов, карта стейкхолдеров и прочее): 
* Google диск: https://drive.google.com/drive/folders/1AqSCg6tvRKSjL7Ro0W1dyWGJGApDTmaN?usp=drive_link
* Yandex диск: https://disk.yandex.ru/d/NXGCviElYyTj4w (не поодерживается доступ без авторизации, могут быть сбои в инфраструктуре Яндекс Облака)

## Запуск

1. Установите Python 3.10+ и запустите [Ollama](https://ollama.com/download).
2. Загрузите модель командой `ollama pull gemma4:e4b`.
3. В Windows запустите `src/LabCheker/start.cmd` и откройте http://127.0.0.1:8000.

Чтобы запустить вручную, из папки `src/LabCheker` выполните:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app
```

Выберите задание, вставьте код или загрузите файл `.cs`/`.txt` в UTF-8 до 128 КБ. Страница обновит статус и покажет итог и пояснения модели. Критерии загружаются из `criteria/criteria_json.json` в базу при запуске. API доступно по пути `/docs`.

По умолчанию используются `src/LabCheker/labchecker.db` и локальный Ollama. Для отдельной базы задайте `LAZUR_DB_PATH`. Для другой модели, адреса, таймаута или размера контекста Ollama задайте `LAZUR_OLLAMA_MODEL`, `LAZUR_OLLAMA_URL` (полный адрес `/api/chat`), `LAZUR_OLLAMA_TIMEOUT` (секунды, по умолчанию `300`), `LAZUR_OLLAMA_NUM_CTX` (необязательно, например `8192`) или `LAZUR_OLLAMA_TRUST_ENV` (`0`/`1`). Для ограничения глубины очереди доступна переменная `LAZUR_MAX_QUEUE_SIZE` (по умолчанию `200`). Запускайте приложение в одном процессе.

## Запуск в Docker

Контейнеризация описана в `Dockerfile` и `docker-compose.yml` (образ работает от непривилегированного пользователя, SQLite хранится в томе `lazur_data`). При необходимости скопируйте `.env.example` в `.env` и настройте переменные.

1. **С Ollama на хост-машине (рекомендуется, если модель `gemma4:e4b` уже загружена локально):**
   ```powershell
   docker compose up -d --build
   ```
   Приложение будет доступно на http://127.0.0.1:8000 (подключается к Ollama по `http://host.docker.internal:11434/api/chat`).

2. **Полностью в Docker (включая контейнер Ollama и загрузку модели):**
   В `.env` задайте `LAZUR_OLLAMA_URL=http://ollama:11434/api/chat`, затем выполните:
   ```powershell
   docker compose --profile ollama up -d --build
   ```
   Остановка: `docker compose down` (добавьте `--profile ollama`, если запускали с контейнером Ollama). Данные сохраняются в томах `lazur_data` и `ollama_models`.
