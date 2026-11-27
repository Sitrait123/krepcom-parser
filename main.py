from processing import fetch_page, parse_page, save_csv
import requests
import time
import logging

logger = logging.getLogger(__name__)

def main():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(message)s",
        handlers=[
                logging.FileHandler("parser.log", encoding="utf-8"),
                logging.StreamHandler()
        ]
    )

    urls = [
        "https://spb.krepcom.ru/catalog/bolty-vinty-avtomobilnye/",
        "https://spb.krepcom.ru/catalog/autoklipsy/",
        "https://spb.krepcom.ru/catalog/vityazhnie_zaklepki/potaynie/",
        "https://spb.krepcom.ru/catalog/rezbovye_zaklepki/s-nasechkami/",
        "https://spb.krepcom.ru/catalog/rezbovye_zaklepki/stalnye/",
        "https://spb.krepcom.ru/catalog/rezbovye_zaklepki/shestigrannye/",
        "https://spb.krepcom.ru/catalog/khomuty-razdel/16-mm/",
        "https://spb.krepcom.ru/catalog/khomuty-razdel/u-p-obraznie-skobi/otsinkovannye/stalnye/"
    ]

    data = []
    seen_urls = set()
    consecutive_failures = 0
    limit = 150

    logger.info("Начало сбора | Категорий: %s | Лимит: %s", len(urls), limit)

    for url in urls:
        logger.info("Загрузка категории: %s", url)
        try:
            time.sleep(2)
            html = fetch_page(url)
            consecutive_failures = 0

        except (requests.exceptions.Timeout, requests.exceptions.ConnectionError, requests.exceptions.HTTPError) as e:
            error_name = type(e).__name__
            if isinstance(e, requests.exceptions.HTTPError):
                status_code = e.response.status_code
                error_name = f"HTTP {status_code}"

                if status_code == 404:
                    logger.warning("Категория не найдена (404): %s", url)
                    consecutive_failures = 0
                    continue
                
                if status_code not in (500, 502, 503, 504):
                    logger.error("Сбор остановлен | Причина: %s | URL: %s", error_name, url)
                    break

            consecutive_failures += 1
            logger.warning("Категория пропущена | Причина: %s | URL: %s | Сбоев подряд: %s/3", error_name, url, consecutive_failures)
            if consecutive_failures >= 3:
                logger.error("Сбор остановлен: три последовательных сбоя")
                break

            continue

        conclusion = parse_page(html, url)

        if not conclusion:
            logger.warning("Не удалось извлечь товары: %s", url)
            continue

        for product in conclusion:
            if product["url"] in seen_urls:
                continue

            seen_urls.add(product["url"])
            data.append(product)

            if len(data) >= limit:
                break

        logger.info("Категория обработана | Извлечено: %s | Всего собрано: %s/%s", len(conclusion), len(data), limit)

        if len(data) >= limit:
            break

    if data:
        save_csv(data, "Result.csv")

        logger.info("Результат сохранён | Файл: Result.csv | Товаров: %s/%s", len(data), limit)

        if len(data) < limit:
            logger.warning("Собрано меньше запрошенного количества товаров")

    else:
        logger.error("Данные не собраны. CSV не перезаписан.")

if __name__ == "__main__":
    try:
        main()
    except Exception:
        logger.exception("Непредвиденная ошибка. Работа парсера прервана.")
        raise SystemExit(1)