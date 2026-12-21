import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.parse import parse_qs, unquote, urlsplit

from shopping import create_app, danish, database, initialize, shops


# Small public-facing DOM fixtures. All Chromium requests are fulfilled locally.
# Bilka asks a new session to sign in, then for a postcode; it collapses the
# quantity control and saves the latest count in the background.
BILKA = """
<style>
  .add-to-basket { position: relative }
  .add-to-basket--collapsed .add-to-basket-btn { position: absolute; inset: 0 }
  .overlay { position: fixed; inset: 0 }
</style>
<h6>0 varer</h6>
<div class="product-card"></div>
<template>
  <div class="product-card" data-productid="19689">
    <a href="/produkt/arla-soedmaelk-35-fedt/19689/"></a>
    <img class="product-image" data-src="https://images.example/milk.jpg">
    <div class="product-description">
      <p class="name">Sødmælk 3,5% fedt</p>
      <p class="description"><span>Arla</span><span>1 l</span></p>
    </div>
    <div class="product-price">15,-</div>
    <div class="add-to-basket">
      <button class="add-to-basket-btn" onclick="this.parentElement.className='add-to-basket'">
        <span class="add-to-basket-quantity-editor">0</span></button>
      <button aria-label="Læg i kurv" onclick="add(this)">+</button>
    </div>
  </div>
</template>
<button data-testid="goToBasketBtn" onclick="location.href='/kurv/'">Kurv</button>
<div id="profile" class="overlay" hidden>
  <button data-testid="drawerOptionalBtn" onclick="guest()">Fortsæt uden profil</button></div>
<div data-testid="add-zipcode-drawer" class="overlay" hidden>
  <span data-testid="closeDrawer" onclick="this.parentElement.hidden=true">close</span></div>
<script>
  let held, saving;
  function add(button) {
    if (!sessionStorage.guest) {
      held = button;
      document.getElementById('profile').hidden = false;
      return;
    }
    const box = button.parentElement;
    const count = box.querySelector('.add-to-basket-quantity-editor');
    count.textContent = Number(count.textContent) + 1;
    box.className = 'add-to-basket add-to-basket--collapsed';
    const sku = box.closest('[data-productid]').dataset.productid;
    clearTimeout(saving);
    saving = setTimeout(() => fetch('https://api.bilkatogo.dk/api/shop/v6/ChangeLineCount?u=w&productId='
                                    + sku + '&count=' + count.textContent + '&fullCart=0'), 300);
  }
  function guest() {
    sessionStorage.guest = 1;
    document.getElementById('profile').hidden = true;
    document.querySelector('[data-testid="add-zipcode-drawer"]').hidden = false;
    add(held);
  }
  setTimeout(() => {
    document.querySelector('h6').textContent = '2 varer';
    const html = document.querySelector('template').innerHTML;
    document.querySelector('.product-card').outerHTML = html.replaceAll('19689', '999') + html;
  }, 120);
</script>
"""

# REMA renders inert product links that only handle Tilføj once Nuxt hydrates.
REMA = """
<a href="/varer/mejeri/maelk-mv/20494-letmaelk-15-fedt">
  <img src="/milk.jpg"><h2>LETMÆLK</h2><span>1 LTR. / REMA 1000</span>
  <span class="row-span-2">10</span><span>95</span>
  <span aria-label="Antal">0</span>
  <button aria-label="Tilføj">+</button>
</a>
<button aria-label="Indkøbsliste" onclick="document.querySelector('aside').hidden=false">List</button>
<aside role="dialog" hidden>Shopping list</aside>
<script>
  const nuxt = {isHydrating: true};
  window.useNuxtApp = () => nuxt;
  setTimeout(() => {
    document.querySelectorAll('button[aria-label="Tilføj"]').forEach(button =>
      button.addEventListener('click', event => {
        event.preventDefault();
        const count = button.previousElementSibling;
        count.textContent = Number(count.textContent) + 1;
        sessionStorage.setItem('chosen', button.parentElement.getAttribute('href'));
        sessionStorage.setItem('units', count.textContent);
      }));
    nuxt.isHydrating = false;
  }, 400);
</script>
"""


class DanishShopsTests(unittest.TestCase):
    def test_previously_added_shop_keeps_its_id(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "app.db"
            with database(path) as db:
                db.execute("CREATE TABLE shops (id TEXT PRIMARY KEY, name TEXT, url TEXT UNIQUE, profile TEXT)")
                db.execute("INSERT INTO shops VALUES ('original', 'Bilka', ?, NULL)",
                           (danish.STORES[danish.BILKA],))
            initialize(path)
            client = create_app(path).test_client()
            stores = [s for s in client.get("/api/state").json["shops"] if s["url"]]
            self.assertEqual([(s["id"], s["kind"]) for s in stores],
                             [("original", danish.BILKA), ("rema1000", danish.REMA)])
            self.assertEqual(client.post("/api/jobs/unknown/window", json={}).status_code, 404)

    def test_only_ready_jobs_can_fill_and_server_controls_quantities(self):
        with TemporaryDirectory() as tmp, patch.object(danish.ShoppingWindows, "start") as start:
            path = Path(tmp) / "app.db"
            client = create_app(path).test_client()
            lines = [dict(name="Milk", quantity=2, product={"id": "20494"})]
            data = dict(profile=shops.discover("https://shop.rema1000.dk/"), lines=lines)
            with database(path) as db:
                db.execute("INSERT INTO jobs VALUES ('test','rema1000','waiting',?)", (json.dumps(data),))
            url = "/api/jobs/test/window"
            self.assertEqual(client.post(url, json={}).status_code, 400)
            start.assert_not_called()
            with database(path) as db:
                db.execute("UPDATE jobs SET status='ready' WHERE id='test'")
            start.return_value = {"state": "filling"}
            self.assertEqual(client.post(url, json={"quantity": 99}).status_code, 202)
            start.assert_called_once_with("test", danish.REMA, lines)

    def test_browser_search_and_cart_controls(self):
        for kind, html, sku, price in [(danish.BILKA, BILKA, "19689", "15,00 kr."),
                                       (danish.REMA, REMA, "20494", "10,95 kr.")]:
            with self.subTest(shop=kind), danish.shopping_page(kind) as page:
                saved = {}

                def respond(route):
                    url = urlsplit(route.request.url)
                    if url.path.endswith("/ChangeLineCount"):
                        query = parse_qs(url.query)
                        saved[query["productId"][0]] = int(query["count"][0])
                        route.fulfill(json={"productAmount": int(query["count"][0])},
                                      headers={"Access-Control-Allow-Origin": "*"})
                    else:
                        content = "Din kurv" if url.path == "/kurv/" else html
                        route.fulfill(content_type="text/html; charset=utf-8", body=content)

                page.route("**/*", respond)
                matches = danish.search(page, kind, "Milk")
                self.assertIn("mælk", unquote(page.url))
                product = matches[-1]
                self.assertEqual(product["id"], sku)
                self.assertTrue(product["image"].endswith("milk.jpg"))
                self.assertTrue(product["description"])
                self.assertEqual(product["price"], price)
                lines = [dict(name="Milk", product=product, quantity=2),
                         dict(name="Letmælk", product=product, quantity=1),
                         dict(name="Coffee", skipped=True, quantity=1)]
                danish.fill(page, kind, lines, lambda _: None)
                if kind == danish.BILKA:
                    self.assertEqual(saved, {sku: 3})
                    self.assertEqual(page.url, "https://www.bilkatogo.dk/kurv/")
                else:
                    self.assertIn(sku, page.evaluate("sessionStorage.chosen"))
                    self.assertEqual(page.evaluate("sessionStorage.units"), "3")
                    self.assertTrue(page.locator('aside[role="dialog"]').is_visible())
