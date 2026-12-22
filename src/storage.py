"""Локальное JSON-хранилище сообщений мессенджера VO."""

from __future__ import annotations

import json
import os
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_DEFAULT_STORAGE_PATH = Path("data/messages.json")


def _storage_path() -> Path:
    return Path(os.environ.get("VO_STORAGE_PATH", _DEFAULT_STORAGE_PATH))


def _report_error(message: str) -> None:
    print(f"Ошибка: {message}", file=sys.stderr)


def _valid_chat_id(chat_id: object) -> bool:
    return isinstance(chat_id, int) and not isinstance(chat_id, bool)


def _valid_text(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _parse_timestamp(value: str) -> datetime:
    """Разбирает ISO 8601 и сравнивает даты в единой временной зоне."""
    if value.endswith("Z"):
        value = value[:-1] + "+00:00"
    moment = datetime.fromisoformat(value)
    if moment.utcoffset() is None:
        raise ValueError("время сообщения должно содержать часовой пояс")
    return moment.astimezone(timezone.utc)


def _valid_message(message: object) -> bool:
    """Проверяет структуру записи, прежде чем читать или менять архив."""
    if not isinstance(message, dict):
        return False
    if not (
        _valid_text(message.get("text"))
        and _valid_text(message.get("sender"))
        and _valid_chat_id(message.get("chat_id"))
        and isinstance(message.get("timestamp"), str)
    ):
        return False
    try:
        _parse_timestamp(message["timestamp"])
    except (ValueError, OverflowError):
        return False
    return True


def _read_messages(path: Path) -> list[dict[str, Any]] | None:
    """Пустой архив возвращает [], повреждённый — None."""
    try:
        with path.open(encoding="utf-8") as file:
            data = json.load(file)
    except FileNotFoundError:
        return []
    except (OSError, ValueError) as error:
        _report_error(f"не удалось прочитать историю: {error}")
        return None

    if not isinstance(data, list) or not all(_valid_message(item) for item in data):
        _report_error("файл истории имеет неверный формат")
        return None
    return data


def _write_messages(path: Path, messages: list[dict[str, Any]]) -> bool:
    """Сначала пишет во временный файл, затем атомарно заменяет архив."""
    temporary_path = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=path.parent,
            prefix=path.name + ".", suffix=".tmp", delete=False,
        ) as file:
            temporary_path = Path(file.name)
            json.dump(messages, file, ensure_ascii=False, indent=2, allow_nan=False)
            file.write("\n")
            file.flush()
            os.fsync(file.fileno())
        temporary_path.replace(path)
    except (OSError, ValueError) as error:
        _report_error(f"не удалось сохранить сообщение: {error}")
        return False
    finally:
        if temporary_path is not None:
            try:
                temporary_path.unlink(missing_ok=True)
            except OSError as error:
                _report_error(f"не удалось удалить временный файл: {error}")
    return True


def send_message(text: str, sender: str, chat_id: int) -> bool:
    """Проверяет и сохраняет сообщение. True означает успешную запись."""
    if not _valid_text(text):
        _report_error("сообщение не должно быть пустым")
        return False
    if not _valid_text(sender):
        _report_error("необходимо указать автора сообщения")
        return False
    if not _valid_chat_id(chat_id):
        _report_error("идентификатор чата должен быть целым числом")
        return False

    path = _storage_path()
    messages = _read_messages(path)
    if messages is None:
        return False

    messages.append({
        "text": text.strip(),
        "sender": sender.strip(),
        "chat_id": chat_id,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    })
    return _write_messages(path, messages)


def load_history(chat_id: int) -> list[dict]:
    """Возвращает только сообщения выбранного чата в хронологическом порядке."""
    if not _valid_chat_id(chat_id):
        _report_error("идентификатор чата должен быть целым числом")
        return []

    messages = _read_messages(_storage_path())
    if messages is None:
        return []

    history = [message for message in messages if message["chat_id"] == chat_id]
    return sorted(history, key=lambda message: _parse_timestamp(message["timestamp"]))
