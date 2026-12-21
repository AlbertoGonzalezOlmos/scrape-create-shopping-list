# Cartly

Cartly is a local, single-user shopping list app. It runs independently of the
original recipe-to-PDF workflow below. No model key or store login is required.

## Run the app

From the repository root with Python 3.11+:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-shopping.txt
python -m playwright install chromium
python -m shopping
```

Open <http://127.0.0.1:5050>. To run the offline tests:

```sh
python -m unittest discover -s tests -v
```

The offline tests can't detect changes to the real shops. If BilkaToGo or REMA 1000
searches or fills stop working, check both connectors against the live sites. This
fills a guest basket in a throwaway browser and places no order:

```sh
CARTLY_LIVE=1 python -m unittest tests.test_live -v
```

## Try it

1. Send the two sample lists with **Send all to agent**. Each list runs as a separate job. You can also send just one list from its `...` menu.
2. Pick a milk. The agent remembers the product for that item name in Fresh Market, not in Blue Basket. Review either demo cart without making a purchase.
3. Change or forget the milk under **Preferred items**, then use **Edit list** and send it again. Saved choices are checked against the current results. When a product is unavailable, you can choose a substitute, skip it, or edit the list.
4. Use **New list** or **Add item** to paste one item per line. Write `2x Milk` for two units. Lists support up to 60 lines and 99 units per item.
5. Choose **Add shop** in a list's dropdown or on the Shops page. Supply the final public HTTPS homepage, including any locale prefix. Compatibility is checked on first use.

## Storefront support

The Python agent searches public catalogs and saves a per-shop connector profile.
Check products, stock, prices and quantities at the shop before paying.
Cartly never submits an order, chooses pickup or handles payment.

### BilkaToGo and REMA 1000

Both shops are in the dropdown. If a list previously failed with "No compatible
cart found", restart Cartly, reload the page and choose **Try again**. Existing
shop IDs and lists are preserved. Use Danish product names (for example `mælk`,
`2x æg`, `rugbrød`); the English starter lists and a few common terms are translated.
Cartly shows up to 24 results per item from the shop's search page.

These shops keep the basket in the browser rather than offering a prefilled
cart permalink. After choosing products, click the fill button in Cartly:

- [BilkaToGo](https://www.bilkatogo.dk/): **Fill cart & review** adds items as a guest, allows only necessary cookies, skips the postcode prompt and opens **Kurv**. Sign in or choose your store there; prices and stock can vary by store.
- [REMA 1000](https://shop.rema1000.dk/): **Fill list & review** adds items to **Indkøbsliste**. Continue with **Køb & Hent** at participating shops.

Each fill opens a new, isolated Chromium window on the computer running Cartly.
Leave it open and let the agent finish. The agent checks the selected product ID
and quantity on each card. If a product disappears or a control is blocked,
it stops rather than substituting or clicking again. Check any partial list in
that window. Product names in Cartly also link to the shop's product pages.
Sign in or complete any verification yourself and finish in the same window.
Closing it or stopping the server can discard that guest cart.

### Other connectors

- **Demo shops** use a local sample catalog and simulated carts.
- **Shopify** uses a single public catalog snapshot for small stores. Larger stores use predictive search (up to 10 products per query) and available variants. Prices are in the store's currency. [Cart permalinks](https://shopify.dev/docs/apps/build/checkout/create-cart-permalinks) open the storefront cart.
- **WooCommerce 10+** requires a detectable version, the public Store API, and [shareable checkout URLs](https://woocommerce.com/document/creating-sharable-checkout-urls-in-woocommerce/). Searches include up to 50 simple products. **Opening this link replaces the shop's existing cart and coupons** and opens checkout for review.

Not all stores expose these features. Redirects, restricted catalogs, custom
checkout flows, and unrelated platforms may require another connector. Unsupported
stores report an error rather than falling back to a demo. To extend support,
add discovery, a search tool returning stable product IDs, and cart URL generation
in `shopping/shops.py`. See `tests/test_shopping.py` for example storefront responses.

## Storage

Lists and active job IDs live in this browser's local storage. SQLite stores
shops, preferences, job snapshots and demo carts in `instance/cartly.sqlite3`.
The page polls for pending choices and resumes them on reload. Searches interrupted
by stopping the server must be resent. Preference edits use the last selection's
alternatives; forget a choice to see current results next time.

Keep the server on localhost; there are no user accounts. Sending a list to a
real shop can share item names with that shop and load photos from its image hosts.

Demo photos: [DummyJSON groceries](https://dummyjson.com/products/category/groceries)
and [TheMealDB ingredients](https://www.themealdb.com/api.php). DM Sans is bundled
under the SIL Open Font License in `shopping/static/fonts/OFL.txt`.

## Original recipe workflow

The website sundpaabudget.dk is a great resource to get diverse, healty and tasty meals every week.

In this repository I am automating what we have been doing every week for a while now in my family:

1. get recipes and ingredients from the latest week in sundpaabudget.dk, flexitarisk plan.
1. use `llama3.1 70b` (or 405b) through `groq` or `togetherai` to group ingredients by aile and create a shopping list to print/send by email.

TODO:
- asynchronous categorization of ingredients.
- send list of recipes and ingredients to a list of email addresses.
