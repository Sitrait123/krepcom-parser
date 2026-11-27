from processing import parse_page, save_csv
import csv
import pytest
import requests
import processing

from unittest.mock import Mock

BASE_URL = "https://spb.krepcom.ru"


def make_html(price="60 / шт руб.", stock="27 шт"):
    stock_html = (
        f'<div class="sklad-amount__row">{stock}</div>'
        if stock is not None else ""
    )

    return f"""
    <div class="catalog-section">
        <div class="subsections-list-catalog">
            <div class="subsection-container" data-entity="item">

                <div class="subsection-container-info">
                    <a href="/catalog/test-product/">
                        Тестовый товар
                    </a>
                </div>

                <div class="product-card-sku">
                    Арт. WN001
                </div>

                <div class="cart-new-price">
                    {price}
                </div>

                <div class="cart-new-amount">
                    {stock_html}
                </div>

            </div>
        </div>
    </div>
    """


def test_parse_page_success():
    html = make_html()
    products = parse_page(html, BASE_URL)

    assert products == [
        {
            "title": "Тестовый товар",
            "article": "WN001",
            "price": 60.0,
            "price_unit": "шт",
            "stock": 27,
            "stock_unit": "шт",
            "url": "https://spb.krepcom.ru/catalog/test-product/"
        }
    ]


def test_parse_page_package():
    html = make_html(
        price="1 698 / уп руб.",
        stock="1 \n\t уп"
    )

    products = parse_page(html, BASE_URL)

    assert len(products) == 1
    assert products[0]["price"] == 1698.0
    assert products[0]["price_unit"] == "уп"
    assert products[0]["stock"] == 1
    assert products[0]["stock_unit"] == "уп"


def test_parse_page_without_stock():
    html = make_html(stock=None)
    products = parse_page(html, BASE_URL)

    assert len(products) == 1
    assert products[0]["stock"] is None
    assert products[0]["stock_unit"] is None


def test_parse_page_without_price():
    html = make_html(price="Цена обновляется")
    products = parse_page(html, BASE_URL)

    assert products == []


def test_save_csv_success(tmp_path):
    filename = tmp_path / "test.csv"

    products = [
        {
            "title": "Первый товар",
            "article": "WN001",
            "price": 60.0,
            "price_unit": "шт",
            "stock": 27,
            "stock_unit": "шт",
            "url": "https://example.com/1"
        },
        {
            "title": "Второй товар",
            "article": "WN002",
            "price": 1698.0,
            "price_unit": "уп",
            "stock": None,
            "stock_unit": None,
            "url": "https://example.com/2"
        }
    ]

    save_csv(products, filename)

    with open(filename, newline="", encoding="utf-8") as file:
        reader = csv.DictReader(file)
        rows = list(reader)

    assert len(rows) == 2

    for row, product in zip(rows, products):
        expected = {
            key: str(value) if value is not None else ""
            for key, value in product.items()
        }

        assert row == expected

def test_fetch_page_success(monkeypatch):
    response = Mock()
    response.text = "<html>Success</html>"

    mock_get = Mock(return_value=response)
    monkeypatch.setattr(processing.requests, "get", mock_get)

    result = processing.fetch_page("https://example.com")

    assert result == "<html>Success</html>"
    assert mock_get.call_count == 1


@pytest.mark.parametrize("error", [
    requests.exceptions.Timeout,
    requests.exceptions.ConnectionError,
])
def test_fetch_page_retry_success(monkeypatch, error):
    response = Mock()
    response.text = "<html>Success</html>"

    mock_get = Mock(side_effect=[error(), response])
    mock_sleep = Mock()

    monkeypatch.setattr(processing.requests, "get", mock_get)
    monkeypatch.setattr(processing.time, "sleep", mock_sleep)

    result = processing.fetch_page("https://example.com")

    assert result == "<html>Success</html>"
    assert mock_get.call_count == 2
    mock_sleep.assert_called_once_with(3)


def test_fetch_page_retry_exhausted(monkeypatch):
    mock_get = Mock(side_effect=requests.exceptions.Timeout)
    mock_sleep = Mock()

    monkeypatch.setattr(processing.requests, "get", mock_get)
    monkeypatch.setattr(processing.time, "sleep", mock_sleep)

    with pytest.raises(requests.exceptions.Timeout):
        processing.fetch_page("https://example.com")

    assert mock_get.call_count == 3
    assert mock_sleep.call_count == 2


@pytest.mark.parametrize("status_code", [500, 502, 503, 504])
def test_fetch_page_http_retry(monkeypatch, status_code):
    failed_response = requests.Response()
    failed_response.status_code = status_code

    success_response = Mock()
    success_response.text = "<html>Success</html>"

    mock_get = Mock(
        side_effect=[failed_response, success_response]
    )
    mock_sleep = Mock()

    monkeypatch.setattr(processing.requests, "get", mock_get)
    monkeypatch.setattr(processing.time, "sleep", mock_sleep)

    result = processing.fetch_page("https://example.com")

    assert result == "<html>Success</html>"
    assert mock_get.call_count == 2
    mock_sleep.assert_called_once_with(3)


@pytest.mark.parametrize("status_code", [401, 403, 404, 429])
def test_fetch_page_http_no_retry(monkeypatch, status_code):
    response = requests.Response()
    response.status_code = status_code

    mock_get = Mock(return_value=response)
    mock_sleep = Mock()

    monkeypatch.setattr(processing.requests, "get", mock_get)
    monkeypatch.setattr(processing.time, "sleep", mock_sleep)

    with pytest.raises(requests.exceptions.HTTPError):
        processing.fetch_page("https://example.com")

    assert mock_get.call_count == 1
    mock_sleep.assert_not_called()

@pytest.mark.parametrize("price", [
    "от 150 / шт руб.",
    "100–200 / шт руб.",
    "— / шт руб.",
    "/ шт руб."
])
def test_parse_page_invalid_price(price, caplog):
    products = parse_page(make_html(price=price), BASE_URL)

    assert products == []
    assert "некорректная цена" in caplog.text


@pytest.mark.parametrize("stock", [
    "Более 100 шт",
    "В наличии",
    "Под заказ",
    "2,5 кг"
])
def test_parse_page_invalid_stock(stock, caplog):
    products = parse_page(make_html(stock=stock), BASE_URL)

    assert len(products) == 1
    assert products[0]["stock"] is None
    assert products[0]["stock_unit"] is None
    assert products[0]["price"] == 60.0
    assert "Некорректный остаток" in caplog.text


def test_parse_page_empty():
    products = parse_page("<html></html>", BASE_URL)

    assert products == []