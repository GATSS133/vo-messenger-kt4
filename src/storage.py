"""Локальное JSON-хранилище сообщений мессенджера VO."""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_DEFAULT_STORAGE_PATH = Path("data/messages.json")


def _storage_path() -> Path:
    """Возвращает путь к файлу хранилища с учётом настройки окружения."""
    return Path(os.environ.get("VO_STORAGE_PATH", _DEFAULT_STORAGE_PATH))


def _report_error(message: str) -> None:
    """Выводит понятную ошибку без аварийного завершения приложения."""
    print(f"Ошибка: {message}", file=sys.stderr)


def _read_messages() -> list[dict[str, Any]] | None:
    """Читает все сообщения; None означает ошибку чтения или формата."""
    path = _storage_path()
    if not path.exists():
        return []

    try:
        with path.open(encoding="utf-8") as file:
            data = json.load(file)
    except (OSError, json.JSONDecodeError) as error:
        _report_error(f"не удалось прочитать историю: {error}")
        return None

    if not isinstance(data, list) or not all(isinstance(item, dict) for item in data):
        _report_error("файл истории имеет неверный формат")
        return None
    return data


def _write_messages(messages: list[dict[str, Any]]) -> bool:
    """Атомарно заменяет файл хранилища новым набором сообщений."""
    path = _storage_path()
    temporary_path = path.with_suffix(path.suffix + ".tmp")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with temporary_path.open("w", encoding="utf-8") as file:
            json.dump(messages, file, ensure_ascii=False, indent=2)
        temporary_path.replace(path)
    except OSError as error:
        _report_error(f"не удалось сохранить сообщение: {error}")
        return False
    return True


def send_message(text: str, sender: str, chat_id: int) -> bool:
    """Проверяет сообщение и сохраняет его. Возвращает True при успехе."""
    if not isinstance(text, str) or not text.strip():
        _report_error("сообщение не должно быть пустым")
        return False
    if not isinstance(sender, str) or not sender.strip():
        _report_error("необходимо указать автора сообщения")
        return False
    if isinstance(chat_id, bool) or not isinstance(chat_id, int):
        _report_error("идентификатор чата должен быть целым числом")
        return False

    messages = _read_messages()
    if messages is None:
        return False

    messages.append(
        {
            "text": text.strip(),
            "sender": sender.strip(),
            "chat_id": chat_id,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
    )
    return _write_messages(messages)


def load_history(chat_id: int) -> list[dict]:
    """Читает историю чата и сортирует её от старых сообщений к новым."""
    if isinstance(chat_id, bool) or not isinstance(chat_id, int):
        _report_error("идентификатор чата должен быть целым числом")
        return []

    messages = _read_messages()
    if messages is None:
        return []

    history = [message for message in messages if message.get("chat_id") == chat_id]
    return sorted(history, key=lambda message: str(message.get("timestamp", "")))
