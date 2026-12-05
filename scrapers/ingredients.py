from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import urljoin

from bs4 import BeautifulSoup
from playwright.sync_api import Browser, Page, TimeoutError as PlaywrightTimeoutError, sync_playwright

from .utils import clean_rows, clean_text, write_csv


SEARCH_URL = "https://www.ingredientsnetwork.com/live/search/searchresults46v2.jsp?site=47&SugType_val=&RecordId_val=&searchtype=all&name="

INGREDIENT_COLUMNS = [
    "Company Name",
    "Company Description",
    "Sales Markets",
    "Primary Business Activity",
    "Categories",
    "Events",
    "Address",
    "Email",
    "Telephone",
    "Website",
]


def _company_links(page: Page) -> list[str]:
    for _ in range(100):
        before = page.locator('a[href*="-comp"][href$=".html"]').count()
        show_more = page.get_by_text("SHOW MORE RESULTS", exact=True)
        if show_more.count():
            try:
                show_more.last.evaluate("(el) => el.click()")
                page.wait_for_timeout(1800)
            except PlaywrightTimeoutError:
                break
        else:
            break
        after = page.locator('a[href*="-comp"][href$=".html"]').count()
        if after <= before:
            break

    hrefs = page.locator('a[href*="-comp"][href$=".html"]').evaluate_all("(els) => els.map(e => e.href)")
    return list(dict.fromkeys(urljoin("https://www.ingredientsnetwork.com/", href) for href in hrefs))


def _extract_company(page: Page, url: str) -> dict[str, str]:
    page.goto(url, wait_until="domcontentloaded", timeout=60000)
    page.wait_for_timeout(2500)
    title = ""
    if page.locator("h1").count():
        title = clean_text(page.locator("h1").first.inner_text(timeout=5000))
    if not title:
        title = clean_text(page.title().replace("About ", "").strip())

    page_text = clean_text(page.locator("body").inner_text(timeout=10000))

    contact_links = page.get_by_text("View all contact information", exact=True)
    for i in range(contact_links.count()):
        candidate = contact_links.nth(i)
        if candidate.is_visible():
            try:
                candidate.evaluate("(el) => el.click()")
                page.wait_for_timeout(1200)
            except PlaywrightTimeoutError:
                pass
            break
    page_text = clean_text(page.locator("body").inner_text(timeout=10000))

    description = _section_text(page_text, "Company description", "Quick facts")
    sales = _section_text(page_text, "Sales markets", "Primary business activity")
    primary = _section_text(page_text, "Primary business activity", "Affiliated categories:")
    categories = _section_text(page_text, "Affiliated categories:", "Upcoming events")
    events = _extract_events(page_text)
    address, email, telephone, website = _extract_contact(page_text)

    if not description:
        description = _description_fallback(page_text)

    return {
        "Company Name": title,
        "Company Description": description,
        "Sales Markets": sales,
        "Primary Business Activity": primary,
        "Categories": categories,
        "Events": events,
        "Address": address,
        "Email": email,
        "Telephone": telephone,
        "Website": website,
        "_Page Text": page_text,
        "_URL": url,
    }


def _section_text(text: str, start: str, end: str) -> str:
    pattern = rf"{re.escape(start)}\s*(.*?)\s*(?={re.escape(end)}|$)"
    match = re.search(pattern, text, re.I | re.S)
    if not match:
        return ""
    value = clean_text(match.group(1))
    value = re.sub(r"\b(?:MORE|REQUEST INFORMATION)\b.*$", "", value, flags=re.I).strip()
    return value


def _description_fallback(text: str) -> str:
    match = re.search(r"Company description\s*(.*?)\s*(?=Quick facts|$)", text, re.I | re.S)
    return clean_text(match.group(1)) if match else ""


def _extract_contact(text: str) -> tuple[str, str, str, str]:
    address_match = re.findall(r"\bAddress\s+(.+?)\s+(?=Email\b|Telephone\b|Website\b|$)", text, re.I | re.S)
    address = ""
    if address_match:
        address = clean_text(address_match[-1])

    email_match = re.findall(r"\b([A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,})\b", text, re.I)
    email = ""
    if email_match:
        email = email_match[-1]

    telephone_match = re.findall(r"(?<!\d)(?:\+\d[\d\s().-]{6,}\d)(?!\d)", text)
    telephone = ""
    if telephone_match:
        telephone = clean_text(telephone_match[-1])

    website_match = re.findall(r"https?://[^\s]+", text, re.I)
    website = ""
    if website_match:
        website = clean_text(website_match[-1].rstrip(".,;"))
    return address, email, telephone, website


def _extract_events(text: str) -> str:
    upcoming_marker = text.lower().rfind("upcoming events")
    recently_marker = text.lower().rfind("recently at")
    top_products_marker = text.lower().rfind("our top products")

    parts: list[str] = []
    if upcoming_marker >= 0:
        end = recently_marker if recently_marker > upcoming_marker else len(text)
        parts.append(clean_text(text[upcoming_marker:end]))
    if recently_marker >= 0:
        end = top_products_marker if top_products_marker > recently_marker else len(text)
        parts.append(clean_text(text[recently_marker:end]))
    return " | ".join(dict.fromkeys(part for part in parts if part))


def _count_search_cards(page: Page) -> dict[str, int]:
    page.goto(SEARCH_URL, wait_until="domcontentloaded", timeout=60000)
    page.wait_for_timeout(4000)
    cards = page.locator('a[href*="-prod"], a[href*="-ing"], a[href*="-ingredient"], a[href*="-finished"]')
    hrefs = cards.evaluate_all("(els) => els.map(e => e.href)")
    soup = BeautifulSoup(page.content(), "html.parser")
    total_ingredients = len(set(h for h in hrefs if h))
    finished_markers = 0
    for node in soup.select("[class*=result], [class*=card]"):
        node_text = clean_text(node.get_text()).casefold()
        if "finished" in node_text:
            finished_markers += 1
    return {
        "total_ingredients": total_ingredients,
        "total_finished_products": finished_markers,
    }


def scrape_ingredients(output_dir: Path) -> dict[str, object]:
    temporary = output_dir / "ingredients_temporary.csv"
    final = output_dir / "ingredients_results.csv"
    raw_rows: list[dict[str, str]] = []

    with sync_playwright() as p:
        browser: Browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            viewport={"width": 1440, "height": 1000},
            locale="en-US",
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                       "(KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
        )
        page = context.new_page()
        try:
            page.goto(SEARCH_URL, wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(5000)
            links = _company_links(page)
            print(f"Ingredients Network: found {len(links)} company records")
            for index, url in enumerate(links, start=1):
                try:
                    raw_rows.append(_extract_company(page, url))
                except (PlaywrightTimeoutError, Exception) as exc:
                    print(f"Warning: failed to extract {url}: {exc}")
                if index % 10 == 0:
                    print(f"Ingredients Network: extracted {index}/{len(links)} companies")
            search_counts = _count_search_cards(page)
        finally:
            browser.close()

    write_csv(temporary, raw_rows, INGREDIENT_COLUMNS)
    rows_for_cleaning = []
    for row in raw_rows:
        company = {}
        for column in INGREDIENT_COLUMNS:
            company[column] = row.get(column, "")
        rows_for_cleaning.append(company)

    cleaned = clean_rows(rows_for_cleaning, INGREDIENT_COLUMNS)
    write_csv(final, cleaned, INGREDIENT_COLUMNS)

    herbs_spices = 0
    physical_delivery = 0
    cognitive_health = 0

    for row in raw_rows:
        page_text = row["_Page Text"].casefold()
        categories = row["Categories"].casefold()

        if "herb" in page_text and "spice" in page_text:
            herbs_spices += 1
        if "physical" in page_text or "physical" in categories:
            physical_delivery += 1
        if "cognitive & mental health" in page_text or "cognitive and mental health" in page_text:
            cognitive_health += 1

    print(f"Ingredients Network: temporary={len(raw_rows)}, final={len(cleaned)}")
    answers = {
        "total_ingredients": search_counts["total_ingredients"],
        "total_finished_products": search_counts["total_finished_products"],
        "herbs_spices": herbs_spices,
        "physical_delivery": physical_delivery,
        "cognitive_health": cognitive_health,
    }
    return {"rows": cleaned, "answers": answers}
