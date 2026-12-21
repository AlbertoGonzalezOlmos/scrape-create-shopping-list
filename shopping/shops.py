"""Discover a storefront's public search and cart tools without a shopper login."""

import ipaddress
import json
import re
import socket
from collections import Counter
from contextlib import contextmanager
from decimal import Decimal
from urllib.parse import quote, urlencode, urljoin, urlsplit

import urllib3
from bs4 import BeautifulSoup

from . import danish, demo


class ShopError(Exception):
    pass


class CatalogUnavailable(ShopError):
    pass


def storefront(url):
    parts = urlsplit(url)
    host = parts.hostname or ""
    if (parts.scheme != "https" or parts.netloc.lower() != host
            or not re.fullmatch(r"[a-z0-9.-]+\.[a-z]{2,}", host)
            or parts.query or parts.fragment or not re.fullmatch(r"[/a-zA-Z0-9_-]*", parts.path)):
        raise ValueError("Use the shop's HTTPS home page, e.g. https://example.com.")
    return f"https://{host}{parts.path.rstrip('/')}/"


def fetch(url):
    parts = urlsplit(url)
    # Pin the connection to a public address, retaining the hostname for TLS.
    host = parts.hostname
    addresses = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    ip = addresses[0][4][0]
    if not ipaddress.ip_address(ip).is_global:
        raise ShopError("Shops must be on the public internet.")
    with urllib3.HTTPSConnectionPool(ip, server_hostname=host, assert_hostname=host,
                                    timeout=urllib3.Timeout(connect=4, read=10)) as pool:
        path = parts.path + ("?" + parts.query if parts.query else "")
        with pool.urlopen("GET", path, headers={"Host": host, "User-Agent": "Cartly/1.0"},
                          retries=False, redirect=False, preload_content=False) as response:
            if 300 <= response.status < 400:
                raise ShopError("The shop redirected the request. Use its final HTTPS home page.")
            if response.status == 404:
                raise CatalogUnavailable("This shop doesn't expose the expected catalog.")
            if response.status == 429:
                raise ShopError("This shop is limiting requests. Wait before trying again.")
            if response.status != 200:
                raise ShopError(f"The shop returned HTTP {response.status}. Check its address and try again.")
            data = response.read(5_000_001)
            if len(data) > 5_000_000:
                raise CatalogUnavailable("The shop response is too large to read.")
            return data


def discover(url):
    for kind, base in danish.STORES.items():
        if url.rstrip("/") == base.rstrip("/"):
            return {"kind": kind, "base": base, "browser": True}
    html = fetch(url).decode("utf-8", "replace")
    page = BeautifulSoup(html, "html.parser")
    if "Shopify.shop" in html or "cdn.shopify.com/shopifycloud" in html:
        # The search form can carry a locale prefix even when the homepage doesn't.
        action = page.select_one('form[action$="/search"]')
        base = url
        if action:
            search = urljoin(url, action["action"])
            if urlsplit(search).netloc == urlsplit(url).netloc:
                base = storefront(search.removesuffix("search"))
        return {"kind": "Shopify", "base": base}
    version = re.search(r'(?:WooCommerce\s+|woocommerce[^"\'\s]*\?ver=)(\d+)\.', html)
    if version and int(version[1]) >= 10:
        return {"kind": "WooCommerce", "base": url}
    raise ShopError("No compatible cart found. Try BilkaToGo, REMA 1000, Shopify or WooCommerce 10+.")


def product(base, sku, name, description, image, price):
    if not re.fullmatch(r"[1-9][0-9]*", str(sku)):
        raise ShopError("The shop returned an invalid product ID.")
    photo = urljoin(base, image or "")
    return dict(id=str(sku), name=name[:180], price=price,
                description=BeautifulSoup(description or "", "html.parser").get_text(" ", strip=True)[:200],
                image=photo if image and urlsplit(photo).scheme == "https" else "")


def shopify_catalog(base):
    # For smaller shops a single catalog snapshot avoids a request per variant
    # group per list line. Never treat a capped page as the full inventory.
    try:
        items = json.loads(fetch(base + "products.json?limit=250"))["products"]
    except (CatalogUnavailable, json.JSONDecodeError, KeyError):
        return None
    if len(items) >= 250:
        return None
    return [p for item in items for p in variants(base, item, catalog=True)]


def variants(base, item, catalog=False):
    for variant in item["variants"]:
        if not variant["available"] or variant.get("requires_selling_plan"):
            continue
        title = item["title"]
        if variant["title"] != "Default Title":
            title += " - " + variant["title"]
        image = (variant.get("featured_image") or {}).get("src") or item.get("featured_image")
        if catalog and not image and item.get("images"):
            image = item["images"][0]["src"]
        description = item.get("body_html") or item.get("description") or item.get("vendor")
        # products.json quotes major units, whereas the Ajax API returns cents.
        price = Decimal(variant["price"]) if catalog else Decimal(variant["price"]) / 100
        yield product(base, variant["id"], title, description, image, f"{price:.2f}")


def shopify(base, query):
    params = urlencode({"q": query, "resources[type]": "product", "resources[limit]": 10,
                        "resources[options][unavailable_products]": "hide"})
    data = json.loads(fetch(base + "search/suggest.json?" + params))
    for result in data["resources"]["results"]["products"]:
        handle = quote(result["handle"], safe="")
        yield from variants(base, json.loads(fetch(base + f"products/{handle}.js")))


def woocommerce(base, query):
    params = urlencode({"search": query, "type": "simple", "per_page": 50})
    for item in json.loads(fetch(base + "wp-json/wc/store/v1/products?" + params)):
        if item["type"] != "simple" or not item["is_purchasable"] or not item["is_in_stock"]:
            continue
        prices = item["prices"]
        amount = Decimal(prices["price"]).scaleb(-prices["currency_minor_unit"])
        image = item["images"][0]["src"] if item["images"] else ""
        yield product(base, item["id"], item["name"], item["short_description"] or item["description"],
                      image, f'{amount} {prices["currency_code"]}')


@contextmanager
def search_session(profile):
    kind = profile["kind"]
    if kind in danish.STORES:
        with danish.shopping_page(kind) as page:
            yield lambda query: danish.search(page, kind, query)
    else:
        yield search_tool(profile)


def search_tool(profile):
    if profile["kind"] == "Demo":
        return demo.search
    if profile["kind"] == "Shopify":
        catalog = shopify_catalog(profile["base"])
        if catalog is not None:
            def local_search(query):
                terms = query.casefold().split()
                return [p for p in catalog if all(t in p["name"].casefold() for t in terms)]
            return local_search

    adapter = {"Shopify": shopify, "WooCommerce": woocommerce}[profile["kind"]]

    def remote_search(query):
        return list({p["id"]: p for p in adapter(profile["base"], query)}.values())
    return remote_search


def cart_url(profile, lines, job_id):
    if profile["kind"] == "Demo" or profile["kind"] in danish.STORES:
        return f"/cart/{job_id}"
    counts = Counter()
    for line in lines:
        counts[line["product"]["id"]] += line["quantity"]
    items = ",".join(f"{sku}:{qty}" for sku, qty in counts.items())
    if profile["kind"] == "Shopify":
        return f"{profile['base']}cart/{items}?storefront=true"
    return f"{profile['base']}checkout-link/?products={items}"
