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


@pytest.mark.parametrize("text,sender,chat_id", [
    ("  ", "Анна", 1),
    ("Привет", "", 1),
    ("Привет", "   ", 1),
    ("Привет", None, 1),
    (42, "Анна", 1),
    ("Привет", "Анна", True),
    ("Привет", "Анна", "1"),
    ("Привет", "Анна", 1.5),
])
def test_invalid_input_leaves_history_unchanged(storage_file, text, sender, chat_id):
    assert send_message("Первое", "Борис", 1)
    original = storage_file.read_bytes()
    assert send_message(text, sender, chat_id) is False
    assert storage_file.read_bytes() == original


@pytest.mark.parametrize("chat_id", [True, "1", None, 1.5])
def test_load_history_invalid_chat_id(storage_file, chat_id):
    assert send_message("Привет", "Анна", 1)
    assert load_history(chat_id) == []


@pytest.mark.parametrize("data", [
    {"messages": []},
    [42],
    [{"text": "Привет", "sender": "Анна", "chat_id": 1}],
    [{"text": "Привет", "sender": "Анна", "chat_id": True,
      "timestamp": "2026-01-02T10:00:00+00:00"}],
    [{"text": "Привет", "sender": "Анна", "chat_id": 1,
      "timestamp": "не дата"}],
    [{"text": "Привет", "sender": "Анна", "chat_id": 1,
      "timestamp": "2026-01-02T10:00:00"}],
])
def test_bad_structure_does_not_destroy_archive(storage_file, data):
    storage_file.write_text(json.dumps(data), encoding="utf-8")
    initial = storage_file.read_bytes()
    assert load_history(1) == []
    assert send_message("Новое", "Анна", 1) is False
    assert storage_file.read_bytes() == initial


def test_invalid_utf8_does_not_crash(storage_file):
    storage_file.write_bytes(b"\xff\xfe")
    assert load_history(1) == []
    assert send_message("Новое", "Анна", 1) is False
    assert storage_file.read_bytes() == b"\xff\xfe"


def test_timezone_offsets_are_sorted_by_actual_time(storage_file):
    messages = [
        {"text": "Позже", "sender": "Анна", "chat_id": 1,
         "timestamp": "2026-01-02T08:30:00Z"},
        {"text": "Раньше", "sender": "Борис", "chat_id": 1,
         "timestamp": "2026-01-02T11:00:00+03:00"},
    ]
    storage_file.write_text(json.dumps(messages), encoding="utf-8")
    assert [message["text"] for message in load_history(1)] == ["Раньше", "Позже"]


def test_write_failure_preserves_history_and_removes_temp_file(storage_file, monkeypatch):
    from pathlib import Path

    assert send_message("Первое", "Анна", 1)
    initial = storage_file.read_bytes()

    def fail_replace(self, target):
        raise OSError("Имитируем сбой записи")

    monkeypatch.setattr(Path, "replace", fail_replace)
    assert send_message("Второе", "Анна", 1) is False
    assert storage_file.read_bytes() == initial
    assert list(storage_file.parent.glob("*.tmp")) == []


def test_multiple_messages_and_unicode(storage_file):
    assert send_message("Первое 📚", "Анна", 1)
    assert send_message("Другой чат", "Борис", 2)
    assert send_message("Второе", "Анна", 1)
    assert [message["text"] for message in load_history(1)] == ["Первое 📚", "Второе"]
    assert len(load_history(2)) == 1
    assert "📚" in storage_file.read_text(encoding="utf-8")
