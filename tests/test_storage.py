"""Модульные тесты локального хранилища сообщений."""

import json

import pytest

from src.storage import load_history, send_message


@pytest.fixture
def storage_file(tmp_path, monkeypatch):
    """Перенаправляет хранилище в изолированный временный файл."""
    path = tmp_path / "messages.json"
    monkeypatch.setenv("VO_STORAGE_PATH", str(path))
    return path


def test_send_message_and_load_history(storage_file):
    """Сохранённое сообщение возвращается только в истории своего чата."""
    assert send_message(" Привет! ", "Анна", 1) is True
    assert send_message("Другой чат", "Борис", 2) is True

    history = load_history(1)

    assert len(history) == 1
    assert history[0]["text"] == "Привет!"
    assert history[0]["sender"] == "Анна"
    assert history[0]["chat_id"] == 1
    assert history[0]["timestamp"]
    assert load_history(2)[0]["text"] == "Другой чат"


def test_send_message_rejects_empty_text(storage_file, capsys):
    """Граничный случай: пустое сообщение не создаёт файл данных."""
    assert send_message("   ", "Анна", 1) is False

    assert not storage_file.exists()
    assert "сообщение не должно быть пустым" in capsys.readouterr().err


def test_load_history_returns_empty_for_missing_chat(storage_file):
    """Граничный случай: отсутствие переписки не считается ошибкой."""
    assert load_history(42) == []


def test_load_history_sorts_messages_by_timestamp(storage_file):
    """История сортируется по времени независимо от порядка в JSON."""
    messages = [
        {"text": "Новое", "sender": "Анна", "chat_id": 1,
         "timestamp": "2026-01-02T10:00:00+00:00"},
        {"text": "Старое", "sender": "Борис", "chat_id": 1,
         "timestamp": "2026-01-01T10:00:00+00:00"},
    ]
    storage_file.write_text(json.dumps(messages), encoding="utf-8")

    assert [message["text"] for message in load_history(1)] == ["Старое", "Новое"]


def test_load_history_handles_corrupted_file(storage_file, capsys):
    """Ошибочный случай: повреждённый JSON не приводит к исключению."""
    storage_file.write_text("{не JSON", encoding="utf-8")

    assert load_history(1) == []
    assert "не удалось прочитать историю" in capsys.readouterr().err


def test_send_message_does_not_overwrite_corrupted_file(storage_file, capsys):
    """Ошибка чтения не приводит к потере существующего файла данных."""
    original = "{не JSON"
    storage_file.write_text(original, encoding="utf-8")

    assert send_message("Привет", "Анна", 1) is False
    assert storage_file.read_text(encoding="utf-8") == original
    assert "не удалось прочитать историю" in capsys.readouterr().err
