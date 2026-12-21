"""Check the connectors against the real BilkaToGo and REMA 1000 sites.

The offline fixtures can't notice when a shop changes its pages. Run this when
a search or a cart fill stops working:

    CARTLY_LIVE=1 python -m unittest tests.test_live -v

Use CARTLY_LIVE=visible to watch the fills in the same kind of window Cartly
opens. Each check fills a guest basket that is discarded with its browser.
Nothing is ordered.
"""

import os
import re
import unittest

from shopping import danish

MODE = os.environ.get("CARTLY_LIVE")
LIST = [("Milk", 2), ("Eggs", 1)]


def basket(page, kind):
    """Read back what the shop itself holds, as {product ID: quantity}."""
    if kind == danish.BILKA:
        cart = page.evaluate("""() => fetch('https://api.bilkatogo.dk/api/shop/v6/Cart?u=w',
                                            {credentials: 'include'}).then(r => r.json())""")
        return {str(entry["product"]["objectID"]): entry["quantity"]
                for group in cart["lines"] for line in group.get("lines", [])
                for entry in line.get("orderlines", [])}
    items = {}
    for entry in page.locator('aside[role="dialog"] [tabindex="0"]:has(img)').all():
        sku = re.search(r"/(\d+)/", entry.locator("img").first.get_attribute("src"))[1]
        items[sku] = int(entry.locator("span").first.inner_text())
    return items


@unittest.skipUnless(MODE, "set CARTLY_LIVE=1 to check the real shops")
class LiveShopsTests(unittest.TestCase):
    def test_search_and_fill(self):
        for kind in danish.STORES:
            with self.subTest(shop=kind), danish.shopping_page(kind, visible=MODE == "visible") as page:
                lines = []
                for name, quantity in LIST:
                    matches = danish.search(page, kind, name)
                    self.assertGreater(len(matches), 1, name)
                    self.assertTrue(all(p["name"] and p["price"] and p["url"] for p in matches), name)
                    self.assertTrue(any(p["image"].startswith("https://") for p in matches), name)
                    lines.append(dict(name=name, quantity=quantity, product=matches[0]))
                self.assertEqual(danish.search(page, kind, "xyzzyqq"), [])
                danish.fill(page, kind, lines, lambda _: None)
                page.wait_for_timeout(1000)
                expected = {line["product"]["id"]: line["quantity"] for line in lines}
                self.assertEqual(basket(page, kind), expected)
