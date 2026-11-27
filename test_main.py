import pytest
import requests
import main

from unittest.mock import Mock


def make_http_error(status_code):
    response = requests.Response()
    response.status_code = status_code

    return requests.exceptions.HTTPError(response=response)


def make_product(number=1):
    return {
        "title": f"Товар {number}",
        "article": f"WN{number}",
        "price": 60.0,
        "price_unit": "шт",
        "stock": 27,
        "stock_unit": "шт",
        "url": f"https://example.com/product/{number}"
    }


@pytest.fixture
def mocks(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)

    fetch = Mock(return_value="<html></html>")
    parse = Mock(return_value=[make_product()])
    save = Mock()

    monkeypatch.setattr(main, "fetch_page", fetch)
    monkeypatch.setattr(main, "parse_page", parse)
    monkeypatch.setattr(main, "save_csv", save)
    monkeypatch.setattr(main.time, "sleep", Mock())
    monkeypatch.setattr(main.logging, "basicConfig", Mock())

    return fetch, parse, save


def test_main_skip_404(mocks, caplog):
    fetch, parse, save = mocks

    fetch.side_effect = [
        make_http_error(404),
        *["<html></html>"] * 7
    ]

    main.main()

    assert fetch.call_count == 8
    assert parse.call_count == 7
    save.assert_called_once_with(
        [make_product()], "Result.csv"
    )
    assert "Категория не найдена (404)" in caplog.text


@pytest.mark.parametrize("status_code", [401, 403, 429])
def test_main_stop_on_http_error(mocks, status_code, caplog):
    fetch, parse, save = mocks

    fetch.side_effect = [
        "<html></html>",
        make_http_error(status_code)
    ]

    main.main()

    assert fetch.call_count == 2
    assert parse.call_count == 1
    save.assert_called_once_with(
        [make_product()], "Result.csv"
    )
    assert "Сбор остановлен" in caplog.text
    assert f"HTTP {status_code}" in caplog.text


def test_main_stop_after_three_failures(mocks, caplog):
    fetch, parse, save = mocks

    fetch.side_effect = [
        "<html></html>",
        requests.exceptions.Timeout(),
        requests.exceptions.ConnectionError(),
        make_http_error(503)
    ]

    main.main()

    assert fetch.call_count == 4
    assert parse.call_count == 1
    save.assert_called_once_with(
        [make_product()], "Result.csv"
    )
    assert "три последовательных сбоя" in caplog.text


def test_main_reset_failure_counter(mocks):
    fetch, parse, save = mocks

    fetch.side_effect = [
        requests.exceptions.Timeout(),
        requests.exceptions.ConnectionError(),
        "<html></html>",
        requests.exceptions.Timeout(),
        make_http_error(503),
        "<html></html>",
        "<html></html>",
        "<html></html>"
    ]

    main.main()

    assert fetch.call_count == 8
    assert parse.call_count == 4
    save.assert_called_once_with(
        [make_product()], "Result.csv"
    )


def test_main_no_data_preserves_csv(mocks, tmp_path, caplog):
    fetch, parse, save = mocks

    filename = tmp_path / "Result.csv"
    filename.write_text("Старые данные", encoding="utf-8")

    fetch.side_effect = requests.exceptions.Timeout

    main.main()

    assert fetch.call_count == 3
    parse.assert_not_called()
    save.assert_not_called()

    assert filename.read_text(
        encoding="utf-8"
    ) == "Старые данные"

    assert "Данные не собраны" in caplog.text


def test_main_empty_category(mocks, caplog):
    fetch, parse, save = mocks

    parse.return_value = []

    main.main()

    assert fetch.call_count == 8
    assert parse.call_count == 8
    save.assert_not_called()

    assert "Не удалось извлечь товары" in caplog.text


def test_main_deduplication(mocks):
    fetch, parse, save = mocks

    parse.return_value = [
        make_product(1),
        make_product(1),
        make_product(2)
    ]

    main.main()

    save.assert_called_once_with(
        [make_product(1), make_product(2)],
        "Result.csv"
    )


def test_main_product_limit(mocks):
    fetch, parse, save = mocks

    products = [
        make_product(number)
        for number in range(200)
    ]

    parse.return_value = products

    main.main()

    assert fetch.call_count == 1
    assert parse.call_count == 1

    save.assert_called_once_with(
        products[:150], "Result.csv"
    )