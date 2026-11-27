import requests
from urllib.parse import urljoin
from bs4 import BeautifulSoup
import csv
import time
import logging

logger = logging.getLogger(__name__)
def fetch_page(url):
    attempt = 0

    while attempt < 3:
        try:
            response = requests.get(url, timeout=10)
            response.raise_for_status()
            return response.text

        except (requests.exceptions.Timeout, requests.exceptions.ConnectionError) as e:
            attempt += 1

            if attempt >= 3:
                raise

            logger.warning("Ошибка %s | URL: %s | Повторная попытка: %s/3", type(e).__name__, url, attempt + 1)

            time.sleep(3)

        except requests.exceptions.HTTPError as e:
            status_code = e.response.status_code

            if status_code in (500, 502, 503, 504):
                attempt += 1

                if attempt >= 3:
                    raise

                logger.warning("HTTP %s | URL: %s | Повторная попытка: %s/3", status_code, url, attempt + 1)

                time.sleep(3)
            else:
                raise

def parse_page(html, base_url):
    html_bs = BeautifulSoup(html, "html.parser")
    page_data = []
    data = html_bs.select('.catalog-section .subsections-list-catalog > .subsection-container[data-entity="item"]')
    for card in data:
        title = card.select_one('.subsection-container-info > a[href]')
        article = card.select_one('.product-card-sku')
        price = card.select_one('.cart-new-price')
        if any(element is None for element in (title, article, price)):
            continue
        url = title.get("href")
        if not url:
            continue
        url = urljoin(base_url, url)
        stock = card.select_one('.cart-new-amount .sklad-amount__row')

        stock = stock.get_text(separator=" ", strip=True) if stock is not None else None
        title = title.get_text(separator=" ", strip=True)
        article = article.get_text(separator=" ", strip=True)
        price = price.get_text(separator=" ", strip=True)

        stock_unit = None

        if stock:
            stock_parts = stock.split()
            stock_unit = stock_parts[-1]
            try:
                stock = int("".join(stock_parts[:-1]))
            except ValueError:
                logger.warning("Некорректный остаток | Артикул: %s | Значение: %r | URL: %s", article, stock, url)
                stock = None
                stock_unit = None
        else:
            stock = None
        if "/" not in price:
            continue
        price_value, price_unit = price.split("/", 1)
        try:
            price = float("".join(price_value.split()).replace(",", "."))
        except ValueError:
            logger.warning("Товар пропущен: некорректная цена | Артикул: %s | Значение: %r | URL: %s", article, price, url)
            continue

        price_unit = price_unit.replace("руб.", "").strip()
        article = article.removeprefix("Арт.").strip()

        page_data.append(
            {
                "title": title,
                "article": article,
                "price": price,
                "price_unit": price_unit,
                "stock": stock,
                "stock_unit": stock_unit,
                "url": url
            }
        )
    return page_data

def save_csv(posts, filename):
    with open(filename, "w", newline = "", encoding = "utf-8") as file:
        writer = csv.DictWriter(
            file,
            fieldnames = [
                "title", "article", "price", "price_unit",
                "stock", "stock_unit", "url"
            ]
        )
        writer.writeheader()
        writer.writerows(posts)