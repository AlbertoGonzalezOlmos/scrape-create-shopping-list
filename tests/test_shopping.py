import json
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest.mock import patch

from shopping import create_app, shops


class ShoppingTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "test.db"
        self.client = create_app(self.path).test_client()

    def submit(self, shop, *names):
        items = [{"name": name, "quantity": 1} for name in names]
        response = self.client.post("/api/jobs", json={"shop": shop, "name": "Test", "items": items})
        self.assertEqual(response.status_code, 202)
        return "/api/jobs/" + response.json["id"]

    def wait(self, url, status):
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            job = self.client.get(url).json
            if job["status"] != "searching":
                self.assertEqual(job["status"], status, job)
                return job
            time.sleep(0.01)
        self.fail("Agent timed out")

    def test_independent_lists_and_persistent_preferences(self):
        first = self.submit("fresh", "Milk", "milk", "Unknown")
        second = self.submit("basket", "Bread")
        self.assertTrue(self.wait(second, "ready")["cart"].startswith("/cart/"))
        job = self.wait(first, "waiting")
        milk, missing = job["lines"]
        self.assertEqual(milk["quantity"], 2)
        self.assertEqual(missing["options"], [])
        self.assertTrue(all(p["image"] and p["description"] for p in milk["options"]))
        choose = first + "/choose"
        self.assertEqual(self.client.post(choose, json={"name": "Milk", "sku": "bread"}).status_code, 400)
        self.client.post(choose, json={"name": "Milk", "sku": "almond-milk"})
        self.assertNotIn("cart", self.wait(first, "waiting"))
        self.client.post(choose, json={"name": "Unknown", "skip": True})
        self.assertTrue(self.wait(first, "ready")["lines"][1]["skipped"])

        self.client = create_app(self.path).test_client()
        again = self.wait(self.submit("fresh", " MILK "), "ready")
        self.assertEqual(again["lines"][0]["product"]["id"], "almond-milk")
        self.wait(self.submit("basket", "Milk"), "waiting")
        prefs = "/api/shops/fresh/preferences"
        self.client.post(prefs, json={"query": "milk", "sku": "whole-milk"})
        changed = self.wait(self.submit("fresh", "milk"), "ready")
        self.assertEqual(changed["lines"][0]["product"]["id"], "whole-milk")
        self.client.post(prefs, json={"query": "milk", "remove": True})
        self.wait(self.submit("fresh", "milk"), "waiting")

    def test_page_sees_which_item_is_searched(self):
        release = Event()
        with patch("shopping.demo.search", side_effect=lambda query: release.wait(3) and []):
            url = self.submit("fresh", "Milk")
            deadline = time.monotonic() + 3
            while self.client.get(url).json["progress"] != "Searching Milk (1/1)":
                self.assertLess(time.monotonic(), deadline, "No progress reported")
                time.sleep(0.01)
            release.set()
            self.assertIsNone(self.wait(url, "waiting")["progress"])

    @patch("shopping.shops.fetch")
    def test_shopify_discovers_locale_and_rechecks_stock(self, fetch):
        url = "https://shop.example/"
        shop = self.client.post("/api/shops", json={"name": "Shop", "url": url}).json["id"]
        variants = [
            {"id": 21, "title": "Small", "price": "2.35", "available": True},
            {"id": 22, "title": "Large", "price": "4.00", "available": True},
        ]
        catalog = {"products": [{"title": "Coffee", "variants": variants,
                                 "body_html": "<p>Roasted</p>", "images": [{"src": "/p.jpg"}]}]}
        fetch.side_effect = [b'<script>Shopify.shop</script><form action="/dk/search"></form>',
                             json.dumps(catalog)]
        first = self.submit(shop, "Coffee", "Coffee")
        job = self.wait(first, "waiting")
        self.assertEqual(job["lines"][0]["options"][0]["image"], url + "p.jpg")
        self.client.post(first + "/choose", json={"name": "Coffee", "sku": "21"})
        self.assertEqual(self.wait(first, "ready")["cart"], url + "dk/cart/21:2?storefront=true")

        variants[0]["available"] = False
        fetch.side_effect = [json.dumps(catalog)]
        second = self.wait(self.submit(shop, "Coffee"), "waiting")
        self.assertEqual(second["lines"][0]["unavailable"], "Coffee - Small")
        self.assertEqual(len(second["lines"][0]["options"]), 1)
        self.assertEqual([call.args[0] for call in fetch.call_args_list],
                         [url, url + "dk/products.json?limit=250", url + "dk/products.json?limit=250"])

    @patch("shopping.shops.fetch")
    def test_shopify_uses_search_on_incomplete_catalog(self, fetch):
        fetch.side_effect = [
            json.dumps({"products": [{}] * 250}),
            json.dumps({"resources": {"results": {"products": [{"handle": "milk"}]}}}),
            json.dumps({"title": "Milk", "variants": [
                {"id": 12, "title": "Default Title", "price": 145, "available": True}
            ]}),
        ]
        search = shops.search_tool({"base": "https://example.org/", "kind": "Shopify"})
        self.assertEqual(search("milk")[0]["price"], "1.45")

    @patch("shopping.shops.fetch")
    def test_woocommerce_handoff_combines_identical_products(self, fetch):
        url = "https://grocer.example/"
        shop = self.client.post("/api/shops", json={"name": "Grocer", "url": url}).json["id"]
        item = dict(id=123, name="Orange Juice", type="simple", is_purchasable=True,
                    is_in_stock=True, short_description="Fresh", images=[{"src": "/juice.jpg"}],
                    prices=dict(price="325", currency_minor_unit=2, currency_code="DKK"))
        results = json.dumps([item, dict(item, id=124, is_in_stock=False)])
        fetch.side_effect = [b'<meta name="generator" content="WooCommerce 10.1.0">', results, results]
        job = self.wait(self.submit(shop, "orange juice", "juice"), "ready")
        self.assertEqual(job["lines"][0]["product"]["price"], "3.25 DKK")
        self.assertEqual(job["cart"], url + "checkout-link/?products=123:2")

    @patch("shopping.shops.fetch", return_value=b"<h1>Unknown platform</h1>")
    def test_unsupported_shop_never_gets_a_fake_cart(self, fetch):
        shop = self.client.post("/api/shops", json={"name": "Other", "url": "https://other.example"})
        job = self.wait(self.submit(shop.json["id"], "Bananas"), "failed")
        self.assertIn("No compatible cart", job["error"])
        self.assertNotIn("cart", job)

    def test_invalid_input(self):
        for url in ("http://store.example", "https://localhost", "https://127.0.0.1", "https://user@x.org"):
            self.assertEqual(self.client.post("/api/shops", json={"name": "Shop", "url": url}).status_code, 400)
        for qty in (0, -2, True, "5", 100):
            body = {"name": "List", "shop": "fresh", "items": [{"name": "Milk", "quantity": qty}]}
            self.assertEqual(self.client.post("/api/jobs", json=body).status_code, 400)
