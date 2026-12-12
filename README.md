# Lazur

Ассистент для обратной связи по лабораторным работам. Веб-интерфейс и API используют общую SQLite и один воркер проверки.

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

По умолчанию используются `src/LabCheker/labchecker.db` и локальный Ollama. Для отдельной базы задайте `LAZUR_DB_PATH`. Для другой модели или адреса Ollama задайте `LAZUR_OLLAMA_MODEL` или `LAZUR_OLLAMA_URL` (полный адрес `/api/chat`). Запускайте приложение в одном процессе.
