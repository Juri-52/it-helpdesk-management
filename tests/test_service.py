import sqlite3
from datetime import date

import pytest

from helpdesk.models import CLOSED, IN_PROGRESS, NEW
from helpdesk.repository import TicketRepository
from helpdesk.service import HelpdeskService, TicketError


@pytest.fixture
def repository(tmp_path):
    repository = TicketRepository(tmp_path / "helpdesk.sqlite3")
    repository.initialize()
    return repository


@pytest.fixture
def service(repository):
    return HelpdeskService(repository, today=lambda: date(2026, 12, 9))


def test_new_ticket_is_persisted(repository, service):
    ticket_id = service.create_ticket("  Wi-Fiの相談  ", " 教室でつながらない  ", "ネットワーク")

    loaded = HelpdeskService(TicketRepository(repository.path)).get_ticket(ticket_id)
    assert (loaded.title, loaded.description, loaded.category) == (
        "Wi-Fiの相談", "教室でつながらない", "ネットワーク"
    )
    assert (loaded.status, loaded.created_at, loaded.closed_at) == (NEW, "2026-12-09", None)


@pytest.mark.parametrize(
    ("title", "description", "category"),
    [
        ("  ", "内容", "端末"),
        ("題" * 81, "内容", "端末"),
        ("件名", "\n", "端末"),
        ("件名", "文" * 2001, "端末"),
        ("件名", "内容", "無効"),
    ],
)
def test_invalid_input_is_not_saved(service, title, description, category):
    with pytest.raises(TicketError):
        service.create_ticket(title, description, category)
    assert service.list_tickets() == []


def test_sql_like_title_is_stored_as_text(service):
    title = "端末の名前に ' と ? が含まれる"
    ticket_id = service.create_ticket(title, "動作確認", "端末")
    assert service.get_ticket(ticket_id).title == title
    assert len(service.list_tickets()) == 1


def test_title_at_maximum_length_is_persisted(service):
    title = "件" * 80
    ticket_id = service.create_ticket(title, "動作確認", "端末")

    loaded = service.get_ticket(ticket_id)
    assert loaded.title == title
    assert len(loaded.title) == 80


def test_status_and_closing_date_across_reopen(repository, service):
    ticket_id = service.create_ticket("相談", "動作確認", "端末")
    service.change_status(service.get_ticket(ticket_id), IN_PROGRESS)
    in_progress = service.get_ticket(ticket_id)
    assert (in_progress.status, in_progress.closed_at) == (IN_PROGRESS, None)

    service.change_status(in_progress, CLOSED)
    closed = service.get_ticket(ticket_id)
    assert (closed.status, closed.closed_at) == (CLOSED, "2026-12-09")

    next_day = HelpdeskService(repository, today=lambda: date(2026, 12, 10))
    next_day.change_status(closed, CLOSED)
    assert next_day.get_ticket(ticket_id) == closed
    next_day.change_status(closed, NEW)
    reopened = next_day.get_ticket(ticket_id)
    assert (reopened.status, reopened.closed_at) == (NEW, None)
    next_day.change_status(reopened, CLOSED)
    assert next_day.get_ticket(ticket_id).closed_at == "2026-12-10"


def test_invalid_status_and_missing_ticket(service):
    ticket_id = service.create_ticket("相談", "動作確認", "端末")
    ticket = service.get_ticket(ticket_id)
    with pytest.raises(TicketError):
        service.change_status(ticket, "完了")
    with pytest.raises(TicketError):
        service.get_ticket(ticket_id + 1)
    assert service.get_ticket(ticket_id) == ticket


def test_stale_window_cannot_overwrite_new_status(repository, service):
    ticket_id = service.create_ticket("相談", "動作確認", "端末")
    old_ticket = service.get_ticket(ticket_id)

    another_window = HelpdeskService(repository, today=lambda: date(2026, 12, 9))
    another_window.change_status(old_ticket, IN_PROGRESS)
    with pytest.raises(TicketError, match="一覧を更新"):
        service.change_status(old_ticket, CLOSED)
    assert service.get_ticket(ticket_id).status == IN_PROGRESS


def test_close_rejects_a_day_before_creation(repository, service):
    ticket_id = service.create_ticket("相談", "動作確認", "端末")
    ticket = service.get_ticket(ticket_id)
    wrong_clock = HelpdeskService(repository, today=lambda: date(2026, 12, 8))
    with pytest.raises(TicketError, match="完了日"):
        wrong_clock.change_status(ticket, CLOSED)
    assert service.get_ticket(ticket_id) == ticket


def test_list_order_and_status_counts(service):
    assert service.status_counts([]) == {NEW: 0, IN_PROGRESS: 0, CLOSED: 0}
    first_id = service.create_ticket("最初", "動作確認", "端末")
    second_id = service.create_ticket("次", "動作確認", "その他")
    service.change_status(service.get_ticket(first_id), IN_PROGRESS)

    tickets = service.list_tickets()
    assert [ticket.id for ticket in tickets] == [second_id, first_id]
    assert service.status_counts(tickets) == {NEW: 1, IN_PROGRESS: 1, CLOSED: 0}


def test_database_rejects_closing_date_before_creation(repository, service):
    ticket_id = service.create_ticket("相談", "動作確認", "端末")
    with sqlite3.connect(repository.path) as connection, pytest.raises(sqlite3.IntegrityError):
        connection.execute(
            "UPDATE tickets SET closed_at = ? WHERE id = ?", ("2026-12-08", ticket_id)
        )
