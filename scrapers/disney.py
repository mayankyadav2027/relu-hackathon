from __future__ import annotations

import os
import re
import time
from pathlib import Path

from selenium import webdriver
from selenium.common.exceptions import (
    ElementClickInterceptedException,
    StaleElementReferenceException,
    TimeoutException,
    WebDriverException,
)
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

from .utils import clean_rows, clean_text, write_csv


URL = "https://disneycruise.disney.go.com/en-in/"
PAGES_TO_LOAD = 35
MAX_SCROLLS = 250


DISNEY_COLUMNS = [
    "Cruise Name",
    "Destination",
    "Departure Port",
    "Duration",
    "Sailing Dates",
    "Price",
    "Card Text",
]


def _extract_cards(driver: webdriver.Chrome) -> list[dict[str, str]]:
    # Read each card in one browser call instead of making many small requests.
    cards = driver.execute_script(
        """
        return Array.from(document.querySelectorAll('.product-card-wrapper')).map(card => ({
          title: card.querySelector('.product-card-content__name')?.innerText || '',
          destinations: Array.from(card.querySelectorAll('.product-card-content__sailing-to li'))
            .map(item => item.innerText),
          dates: card.querySelector('.product-card-footer-wrapper__btn')?.innerText || '',
          price: card.querySelector('.product-card-pricing-row__pricing')?.innerText || '',
          text: card.innerText || ''
        }));
        """
    )
    rows: list[dict[str, str]] = []
    for card in cards:
        title = clean_text(card["title"])
        text = clean_text(card["text"])
        if not title or not text:
            continue
        destinations = []
        for value in card["destinations"]:
            destination = clean_text(value)
            if destination:
                destinations.append(destination)

        row = {
            "Cruise Name": title,
            "Destination": " | ".join(destinations),
            "Departure Port": _extract_departure_port(title),
            "Duration": _extract_duration(title),
            "Sailing Dates": clean_text(card["dates"]) or _extract_sailing_dates(text),
            "Price": clean_text(card["price"]) or _extract_price(text),
            "Card Text": text,
        }
        rows.append(row)
    return rows


def _extract_departure_port(title: str) -> str:
    match = re.search(r"\bfrom\s+(.+)$", title, re.I)
    return clean_text(match.group(1)) if match else ""


def _extract_duration(text: str) -> str:
    match = re.search(r"\b(\d+[- ](?:night|nights|day|days))\b", text, re.I)
    return match.group(1) if match else ""


def _extract_sailing_dates(text: str) -> str:
    matches = re.findall(r"\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{1,2}(?:,\s*\d{4})?", text, re.I)
    if matches:
        return " | ".join(dict.fromkeys(clean_text(value) for value in matches))
    match = re.search(r"\bShow\s+\d+\s+Dates\b", text, re.I)
    return clean_text(match.group(0)) if match else ""


def _extract_price(text: str) -> str:
    match = re.search(r"(?:[$€£₹]\s*[\d,.]+|\bfrom\s+\w+\s+[\d,.]+)", text, re.I)
    return match.group(0) if match else ""


def _has_more_than_two_dates(date_text: str) -> bool:
    match = re.search(r"\bShow\s+(\d+)\s+Dates\b", date_text, re.I)
    if not match:
        return False
    return int(match.group(1)) > 2


def _dismiss(driver: webdriver.Chrome) -> None:
    for text in ("Agree", "Accept", "Accept All", "I Agree", "OK"):
        buttons = driver.find_elements(
            By.XPATH,
            f"//*[self::button or self::a][normalize-space(.)={text!r}]",
        )
        for button in buttons:
            try:
                if button.is_displayed() and button.is_enabled():
                    button.click()
                    time.sleep(1)
                    return
            except (ElementClickInterceptedException, StaleElementReferenceException):
                continue


def _open_view_dates(driver: webdriver.Chrome) -> bool:
    candidates = driver.find_elements(
        By.XPATH,
        "//*[self::button or self::a or @role='button']"
        "[contains(translate(normalize-space(.), 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'view dates')]",
    )
    for candidate in candidates:
        try:
            if candidate.is_displayed() and candidate.is_enabled():
                candidate.click()
                time.sleep(5)
                return True
        except (ElementClickInterceptedException, StaleElementReferenceException):
            continue
    return False


def scrape_disney(output_dir: Path) -> dict[str, object]:
    temporary = output_dir / "disney_temporary.csv"
    final = output_dir / "disney_results.csv"
    rows_by_key: dict[tuple[str, str, str], dict[str, str]] = {}

    options = Options()
    options.add_argument("--window-size=1440,1000")
    options.add_argument("--lang=en-US")
    if os.getenv("DISNEY_HEADLESS", "").strip().lower() in {"1", "true", "yes"}:
        options.add_argument("--headless=new")

    driver = webdriver.Chrome(options=options)
    try:
        driver.set_page_load_timeout(60)
        driver.get(URL)
        WebDriverWait(driver, 30).until(EC.presence_of_element_located((By.TAG_NAME, "body")))
        time.sleep(5)
        _dismiss(driver)
        if "Access Denied" in driver.find_element(By.TAG_NAME, "body").text:
            raise RuntimeError("Disney Cruise Line denied access; no data was fabricated.")
        if not _open_view_dates(driver):
            print("Warning: 'View dates' control was not found; scraping the currently loaded page.")

        # The site loads more cards as we scroll, so save cards after each step.
        no_growth_count = 0
        expected_match = re.search(r"(\d+)\s+Cruises\b", driver.find_element(By.TAG_NAME, "body").text, re.I)
        expected_count = int(expected_match.group(1)) if expected_match else None
        for page_number in range(MAX_SCROLLS):
            previous_count = int(driver.execute_script(
                "return document.querySelectorAll('.product-card-wrapper').length"
            ))
            driver.execute_script(
                "const cards = document.querySelectorAll('.product-card-wrapper');"
                "if (cards.length) cards[cards.length - 1].scrollIntoView({block: 'end'});"
                "else window.scrollTo(0, document.body.scrollHeight);"
            )
            time.sleep(1.5)
            for row in _extract_cards(driver):
                # The same cards stay on the page as new ones are loaded.
                key = (row["Cruise Name"], row["Sailing Dates"], row["Price"])
                rows_by_key[key] = row
            current_count = int(driver.execute_script(
                "return document.querySelectorAll('.product-card-wrapper').length"
            ))
            no_growth_count = no_growth_count + 1 if current_count <= previous_count else 0
            if (page_number + 1) % 5 == 0:
                total = f"/{expected_count}" if expected_count is not None else ""
                print(f"Disney: loaded {current_count}{total} cruise cards; scroll {page_number + 1}")
            if expected_count is not None and current_count >= expected_count:
                break
            if page_number + 1 >= PAGES_TO_LOAD and no_growth_count >= 3:
                break
    except TimeoutException as exc:
        raise RuntimeError("Disney Cruise Line did not load within the configured timeout.") from exc
    except WebDriverException as exc:
        raise RuntimeError(f"Selenium could not load Disney Cruise Line: {exc}") from exc
    finally:
        driver.quit()

    rows = list(rows_by_key.values())
    write_csv(temporary, rows, DISNEY_COLUMNS)
    cleaned = clean_rows(rows, DISNEY_COLUMNS)
    write_csv(final, cleaned, DISNEY_COLUMNS)

    pacific = 0
    holiday = 0
    more_than_2_dates = 0
    miami_london = 0

    for row in cleaned:
        destination = row["Destination"].casefold()
        card_text = row["Card Text"].casefold()
        departure_port = row["Departure Port"].casefold()

        if "pacific" in destination:
            pacific += 1

        holiday_words = ("holiday", "christmas", "thanksgiving", "new year", "merrytime")
        if any(word in card_text for word in holiday_words):
            holiday += 1

        if _has_more_than_two_dates(row["Sailing Dates"]):
            more_than_2_dates += 1

        if "miami" in departure_port or "london" in departure_port:
            miami_london += 1

    print(f"Disney: temporary={len(rows)}, final={len(cleaned)}")
    answers = {
        "pacific": pacific,
        "total": len(cleaned),
        "holiday": holiday,
        "more_than_2_dates": more_than_2_dates,
        "miami_london": miami_london,
    }
    return {"rows": cleaned, "answers": answers}
