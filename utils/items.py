from constants import get_api_key
import os
from utils.market_source import fetch_page


async def fetch_item_market_price(item_id: str):
    """
    Fetches the lowest item market listing for the given item ID from Torn API v2.
    Returns a tuple: (price: int, quantity: int), or (None, None) if no listings found.
    """
    api_key = get_api_key("items")
    if not api_key:
        raise RuntimeError("TORN_API_KEY not set in environment variables")

    try:
        data = await fetch_page('market', int(item_id))

        listings = data.get("itemmarket", {}).get("listings", [])
        if listings:
            # Find the listing with the lowest price
            lowest = min(listings, key=lambda l: l["price"])
            return lowest["price"], lowest.get("amount", 1)

    except Exception as e:
        print(f"❌ Error fetching item market price: {e}")

    return None, None

def normalise_item_name(name: str) -> str:
    return name.lower().replace(" ", "_")
