"""Public storefront searches and user-initiated shopping windows."""

import re
from contextlib import contextmanager
from threading import Lock, Thread
from urllib.parse import parse_qs, quote, urljoin, urlsplit

from bs4 import BeautifulSoup
from playwright.sync_api import Error, expect, sync_playwright
from playwright.sync_api import TimeoutError as PlaywrightTimeout


BILKA = "BilkaToGo"
REMA = "REMA 1000"
STORES = {BILKA: "https://www.bilkatogo.dk/", REMA: "https://shop.rema1000.dk/"}
CARDS = {
    BILKA: '.product-card[data-productid]:has(a[href^="/produkt/"])',
    REMA: 'a[href^="/varer/"]:has(button[aria-label="Tilføj"])',
}
ADD = {BILKA: 'button[aria-label="Læg i kurv"]', REMA: 'button[aria-label="Tilføj"]'}
COUNT = {BILKA: ".add-to-basket-quantity-editor", REMA: '[aria-label="Antal"]'}
HYDRATED = "() => { try { return useNuxtApp().isHydrating === false } catch { return false } }"

# Let the English starter lists work on Danish catalogs, without rewriting
# unfamiliar product names, brands or Danish search terms.
TERMS = {
    "bananas": "bananer", "banana": "banan", "milk": "mælk", "eggs": "æg",
    "avocados": "avocado", "sourdough bread": "surdejsbrød", "bread": "brød",
    "cherry tomatoes": "cherrytomater", "parmesan cheese": "parmesan",
    "olive oil": "olivenolie", "garlic": "hvidløg", "cheese": "ost",
    "apples": "æbler", "coffee": "kaffe", "butter": "smør", "chicken": "kylling",
    "tomatoes": "tomater", "potatoes": "kartofler", "carrots": "gulerødder",
}


class StoreError(Exception):
    pass


@contextmanager
def shopping_page(kind, *, visible=False):
    with sync_playwright() as playwright:
        try:
            browser = playwright.chromium.launch(headless=not visible)
        except Error as exc:
            raise StoreError("Cannot open Chromium. Run python -m playwright install chromium "
                             "and start Cartly on your desktop.") from exc
        try:
            width = 1000 if kind == REMA else 1360
            page = browser.new_page(locale="da-DK", viewport={"width": width, "height": 850})
            page.set_default_timeout(12_000)
            yield page
        finally:
            browser.close()


def load_results(page, kind, query):
    term = TERMS.get(query.casefold(), query)
    if kind == REMA and query.casefold() == "sourdough bread":
        term = "surdej"
    route = "s?query=" if kind == BILKA else "soeg?q="
    response = page.goto(STORES[kind] + route + quote(term, safe=""), wait_until="domcontentloaded")
    if not response or not response.ok or urlsplit(page.url).hostname != urlsplit(STORES[kind]).hostname:
        raise StoreError(f"{kind} couldn't load the search for {query}. Try again later.")

    cards = page.locator(CARDS[kind])
    if kind == BILKA:
        # Bilka shows "0 varer" both before and during the loading skeleton.
        # Wait for an actual SKU first, and only accept zero on a settled page.
        try:
            cards.first.wait_for(timeout=8000)
        except PlaywrightTimeout:
            empty = page.locator("h6").filter(has_text=re.compile(r"^\s*0 varer\s*$", re.I))
            if not empty.is_visible() or page.locator(".product-card").count():
                raise
    else:
        # REMA can show only recipes for a query without any matching products.
        empty = page.get_by_text(re.compile(r"^(Ingen resultater|Opskriftsinspiration)$"))
        cards.first.or_(empty.first).first.wait_for()
    return cards


def read_card(kind, card):
    button = card.select_one(ADD[kind])
    if not button or button.has_attr("disabled"):
        return None
    if kind == BILKA:
        sku = card["data-productid"]
        path = card.select_one('a[href^="/produkt/"]')["href"]
        title = card.select_one(".product-description .name")
        description = card.select_one(".product-description .description")
        image = card.select_one("img.product-image")
        amount = card.select_one(".product-price")
        price = amount.get_text(strip=True).replace(",-", ",00") if amount else ""
    else:
        path = card["href"]
        match = re.search(r"/(\d+)-[^/]+$", path)
        if not match:
            return None
        sku = match[1]
        title = card.select_one("h2")
        description = card.select_one("h2 + span")
        image = card.select_one("img")
        whole = card.select_one(".row-span-2")
        cents = whole.find_next_sibling("span") if whole else None
        price = f"{whole.get_text(strip=True)},{cents.get_text(strip=True)}" if cents else ""
    if not sku.isdecimal() or not title:
        return None
    photo = (image.get("data-src") or image.get("src")) if image else None
    return dict(id=sku, name=title.get_text(strip=True),
                description=description.get_text(" ", strip=True) if description else "",
                image=urljoin(STORES[kind], photo) if photo else "",
                price=price + " kr." if price else "", url=urljoin(STORES[kind], path))


def search(page, kind, query):
    try:
        cards = load_results(page, kind, query)
        markup = cards.evaluate_all("cards => cards.slice(0, 24).map(c => c.outerHTML)")
    except Error as exc:
        raise StoreError(f"Couldn't load {kind} results for {query}. Try again later.") from exc
    products = {}
    for html in markup:
        product = read_card(kind, BeautifulSoup(html, "html.parser").find())
        if product:
            products[product["id"]] = product
    if markup and not products:
        raise StoreError(f"No selectable {kind} products for {query}. Check availability at the shop.")
    return list(products.values())


def basket_saved(sku, quantity):
    def match(response):
        parts = urlsplit(response.url)
        query = parse_qs(parts.query)
        return (parts.hostname == "api.bilkatogo.dk" and parts.path.endswith("/ChangeLineCount")
                and query.get("productId") == [sku] and query.get("count") == [str(quantity)])
    return match


def add_units(card, kind, quantity):
    counter = card.locator(COUNT[kind])
    for count in range(1, quantity + 1):
        # Bilka collapses the quantity control after a few idle seconds,
        # covering the add button. Its badge reopens it without adding.
        collapsed = card.locator(".add-to-basket--collapsed .add-to-basket-btn")
        if kind == BILKA and collapsed.is_visible():
            collapsed.click()
        card.locator(ADD[kind]).click()
        expect(counter).to_have_text(str(count))


def fill(page, kind, lines, progress):
    # Reopen the same searches and identify products by SKU, never by result
    # position. Two different queries may have resolved to the same product.
    items = {}
    for line in lines:
        if product := line.get("product"):
            item = items.setdefault(product["id"], {"query": line["name"], "quantity": 0})
            item["quantity"] += line["quantity"]

    if kind == REMA:
        decline = page.locator("#declineButton")
        page.add_locator_handler(decline, lambda: decline.click())
    else:
        # A new BilkaToGo session asks the shopper to sign in on the first add
        # and holds that item until the drawer closes, then asks for a postcode.
        # Continue as a guest and leave the location to the shopper, who can sign
        # in or choose a store from the window before checkout.
        guest = page.locator('[data-testid="drawerOptionalBtn"]')
        page.add_locator_handler(guest, lambda: guest.click())
        postcode = page.locator('[data-testid="add-zipcode-drawer"]')
        page.add_locator_handler(postcode, lambda: postcode.locator('[data-testid="closeDrawer"]').click())
        # Only the visible browser gets the consent dialog. Allow necessary cookies only.
        cookies = page.locator('#usercentrics-cmp-ui [data-action-type="deny"]')
        page.add_locator_handler(cookies, lambda: cookies.click())
    for i, (sku, item) in enumerate(items.items(), 1):
        progress(f"Adding {item['query']} ({i}/{len(items)})")
        try:
            cards = load_results(page, kind, item["query"])
            if kind == BILKA:
                card = cards.and_(page.locator(f'[data-productid="{sku}"]')).first
            else:
                card = cards.and_(page.locator(f'a[href*="/{sku}-"]')).first
                # REMA renders its cards before Nuxt hydrates them. Until then,
                # a click on Tilføj follows the card's product link instead.
                page.wait_for_function(HYDRATED)
            card.hover()
            counter = card.locator(COUNT[kind])
            expect(counter).to_have_text("0")
            if kind == BILKA:
                # Bilka saves the card's latest count in the background, and
                # loading the next search cancels a save that is still pending.
                with page.expect_response(basket_saved(sku, item["quantity"])) as saved:
                    add_units(card, kind, item["quantity"])
                if not saved.value.ok or saved.value.json().get("productAmount") != item["quantity"]:
                    raise StoreError("BilkaToGo didn't save the quantity.")
            else:
                add_units(card, kind, item["quantity"])
        except (AssertionError, Error, StoreError, ValueError) as exc:
            raise StoreError(f"Stopped at {item['query']}. Check quantities and finish any "
                             "remaining items in the shop window.") from exc

    if kind == BILKA:
        page.locator('[data-testid="goToBasketBtn"]:visible').first.click()
        page.wait_for_url("https://www.bilkatogo.dk/kurv/**")
    else:
        page.locator('button[aria-label="Indkøbsliste"]:visible').first.click()
        expect(page.locator('aside[role="dialog"]')).to_be_in_viewport()


class ShoppingWindows:
    """Keep each visible browser on its own Playwright thread until the user closes it."""

    def __init__(self):
        self.lock = Lock()
        self.windows = {}

    def status(self, key):
        with self.lock:
            return self.windows.get(key)

    def start(self, key, kind, lines):
        with self.lock:
            if key in self.windows and self.windows[key]["state"] != "failed":
                return self.windows[key]
            self.windows[key] = dict(state="filling", message=f"Opening {kind}...")
            Thread(target=self._run, args=(key, kind, lines), daemon=True).start()
            return self.windows[key]

    def _run(self, key, kind, lines):
        def update(state, message):
            with self.lock:
                self.windows[key] = dict(state=state, message=message)

        try:
            with shopping_page(kind, visible=True) as page:
                try:
                    fill(page, kind, lines, lambda message: update("filling", message))
                    update("open", f"Review your items in the {kind} window before paying.")
                except StoreError as exc:
                    update("partial", str(exc))
                except Error:
                    update("partial", f"Check the items manually in the {kind} window.")
                if not page.is_closed():
                    page.wait_for_event("close", timeout=0)
        except StoreError as exc:
            update("failed", str(exc))
            return
        except Error:
            update("failed", "The shop window closed unexpectedly. Check your cart before retrying.")
            return
        with self.lock:
            self.windows.pop(key, None)
