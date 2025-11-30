import logging
import os
import httpx

logger = logging.getLogger(__name__)

EBAY_APP_ID = os.getenv("EBAY_APP_ID", "YOUR-EBAY-APP-ID")  # Placeholder, set in env

class PriceEstimator:
    @staticmethod
    async def estimate_value(brand: str, model: str) -> float:
        """
        Determines estimated value using eBay API (Free Tier) with Heuristic Fallback.
        """
        # 1. Try eBay Browse API
        ebay_price = await PriceEstimator.lookup_market_value_ebay(brand, model)
        if ebay_price > 0:
            logger.info(f"eBay Price Found for {brand} {model}: ${ebay_price}")
            return ebay_price

        # 2. Fallback to Heuristic
        logger.info(f"eBay Price not found/failed. Using heuristic for {brand} {model}.")
        return PriceEstimator._estimate_heuristic(brand, model)

    @staticmethod
    async def lookup_market_value_ebay(brand: str, model: str) -> float:
        """Free market-value estimate using eBay Browse API (no paid key)."""
        if not brand or not model:
            return 0.0

        query = f"{brand} {model}"
        url = "https://api.ebay.com/buy/browse/v1/item_summary/search"
        headers = {
            "X-EBAY-C-ENDUSERCTX": "contextualLocation=country=US",
            "Authorization": f"Bearer {EBAY_APP_ID}"
        }

        async with httpx.AsyncClient() as client:
            try:
                resp = await client.get(url, params={"q": query, "limit": 5}, headers=headers, timeout=5.0)
                if resp.status_code == 200:
                    data = resp.json()
                    prices = []
                    for item in data.get("itemSummaries", []):
                        price_info = item.get("price", {})
                        if price_info and "value" in price_info:
                            try:
                                prices.append(float(price_info["value"]))
                            except ValueError:
                                pass

                    if prices:
                        # Return average of top 5 results
                        return round(sum(prices) / len(prices), 2)
                else:
                    logger.warning(f"eBay API Status: {resp.status_code} - {resp.text[:100]}")
            except Exception as e:
                logger.error(f"[eBay API ERROR] {e}")
        return 0.0

    @staticmethod
    def _estimate_heuristic(brand: str, model: str) -> float:
        """
        Internal fallback logic.
        """
        brand = (brand or "").lower()
        model = (model or "").lower()

        base_prices = {
            "tv": 700, "laptop": 1000, "tablet": 500, "smartwatch": 300,
            "router": 200, "printer": 250, "speaker": 150, "camera": 600,
            "monitor": 300, "desktop": 900, "phone": 800
        }

        multiplier = 1.0
        if "samsung" in brand: multiplier = 1.1
        elif "apple" in brand: multiplier = 1.5
        elif "hp" in brand or "canon" in brand: multiplier = 1.0
        elif "lg" in brand: multiplier = 1.2
        elif "sony" in brand: multiplier = 1.3

        for cat, price in base_prices.items():
            if cat in model or cat in brand:
                return round(price * multiplier, 2)

        return round(300 * multiplier, 2)
