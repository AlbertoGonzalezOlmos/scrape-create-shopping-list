"""The two local shops use the same sample inventory, but independent preferences."""

PRODUCTS = {
    "banana": ("Organic Bananas", "Bunch of 5", 199),
    "avocado": ("Hass Avocados", "Ripe pair", 259),
    "milk": ("Fresh Dairy Milk", "2% milk, 1 L", 219),
    "whole-milk": ("Whole Milk", "3.5% milk, 1 gallon", 459),
    "almond-milk": ("Almond Milk", "Unsweetened, 1 L", 349),
    "eggs": ("Free-range Eggs", "6 large brown eggs", 299),
    "bread": ("Sourdough Bread", "Freshly baked loaf, 500 g", 429),
    "spaghetti": ("Italian Spaghetti", "Durum wheat pasta, 500 g", 199),
    "tomatoes": ("Cherry Tomatoes", "Sweet red tomatoes, 250 g", 249),
    "tomato": ("Beefsteak Tomato", "Large, sold individually", 129),
    "parmesan": ("Parmesan Cheese", "Italian wedge, 150 g", 569),
    "cheddar-cheese": ("Cheddar Cheese", "Mature block, 200 g", 399),
    "cheese": ("Swiss Cheese", "Emmental wedge, 200 g", 479),
    "mozzarella": ("Mozzarella", "Shredded cheese, 200 g", 339),
    "olive-oil": ("Extra Virgin Olive Oil", "Cold pressed, 500 ml", 879),
    "garlic": ("Fresh Garlic", "2 bulbs", 139),
    "apple": ("Gala Apples", "Crisp and sweet, 1 kg", 369),
    "orange-juice": ("Orange Juice", "Pulp free, 1.5 L", 429),
    "juice": ("Fresh Orange Juice", "With pulp, 500 ml", 289),
    "strawberry": ("Local Strawberries", "Fresh, 250 g", 319),
    "strawberries": ("Organic Strawberries", "Fresh, 500 g", 579),
    "blueberries": ("Blueberries", "Fresh, 125 g", 219),
    "coffee": ("Ground Coffee", "Medium roast, 250 g", 689),
    "nescafe-coffee": ("Instant Coffee", "Classic, 100 g", 569),
    "greek-yogurt": ("Greek Yogurt", "Plain, 500 g", 389),
    "yogurt": ("Natural Yogurt", "Low fat, 500 g", 269),
    "chicken-meat": ("Whole Chicken", "Free range, 1.5 kg", 1099),
    "chicken-breast": ("Chicken Breast", "Boneless fillets, 500 g", 679),
    "salmon": ("Fresh Salmon", "Skin-on fillet, 300 g", 849),
    "fish-steak": ("Salmon Steak", "Fresh fish, 200 g", 679),
    "beef-steak": ("Beef Steak", "Sirloin, 250 g", 799),
    "bacon": ("Smoked Bacon", "Sliced, 200 g", 379),
    "rice": ("Basmati Rice", "Long grain, 1 kg", 339),
    "carrots": ("Carrots", "Bunch, 500 g", 139),
    "broccoli": ("Broccoli", "One head", 189),
    "lettuce": ("Green Lettuce", "One head", 139),
    "spinach": ("Baby Spinach", "Washed, 150 g", 209),
    "red-pepper": ("Red Bell Pepper", "One pepper", 149),
    "green-bell-pepper": ("Green Bell Pepper", "One pepper", 139),
    "cucumber": ("Cucumber", "One cucumber", 99),
    "lemon": ("Lemons", "Pair", 120),
    "kiwi": ("Kiwi", "Pair", 150),
    "potatoes": ("Potatoes", "All purpose, 1 kg", 269),
    "red-onions": ("Red Onions", "500 g", 159),
    "butter": ("Salted Butter", "250 g", 259),
    "sugar": ("Cane Sugar", "1 kg", 199),
    "flour": ("Plain Flour", "1 kg", 149),
    "honey-jar": ("Wildflower Honey", "340 g", 459),
    "chocolate": ("Dark Chocolate", "70% cocoa, 100 g", 299),
    "oats": ("Rolled Oats", "Whole grain, 500 g", 239),
    "water": ("Spring Water", "Still, 1 L", 99),
}


def words(text):
    return {word.removesuffix("s") for word in text.lower().replace("-", " ").split()}


def search(query):
    matches = []
    for sku, (title, description, cents) in PRODUCTS.items():
        if words(query) <= words(f"{title} {sku} {description}"):
            matches.append(dict(id=sku, name=title, description=description,
                                image=f"/static/images/{sku}.webp",
                                price=f"${cents / 100:.2f}", cents=cents))
    return matches
