"""Mock data for a fictional shop called Kirana Mart. No real customers or orders."""

# status: processing | shipped | delivered
ORDERS: dict[str, dict] = {
    "KM1001": {"status": "shipped", "amount": 1299, "item": "Steel water bottle", "eta": "2 days", "phone_last4": "4821"},
    "KM1002": {"status": "delivered", "amount": 2499, "item": "Mixer grinder jar", "delivered_days_ago": 2, "phone_last4": "1937"},
    "KM1003": {"status": "processing", "amount": 899, "item": "Cotton bedsheet", "phone_last4": "7766"},
    "KM1004": {"status": "delivered", "amount": 1799, "item": "Desk lamp", "delivered_days_ago": 12, "phone_last4": "3054"},
    "KM1005": {"status": "delivered", "amount": 12500, "item": "Air fryer", "delivered_days_ago": 3, "phone_last4": "9012"},
    "KM1006": {"status": "shipped", "amount": 2199, "item": "Backpack", "eta": "3 days", "phone_last4": "2288"},
    "KM1007": {"status": "delivered", "amount": 3200, "item": "Pressure cooker", "delivered_days_ago": 1, "phone_last4": "6140"},
    "KM1008": {"status": "processing", "amount": 4500, "item": "Wall clock set", "phone_last4": "5573"},
}

REFUND_WINDOW_DAYS = 7
REFUND_AUTO_LIMIT_INR = 5000
MAX_VERIFY_ATTEMPTS = 3

# Knowledge base: FAQ text for every language, loaded from bhashadesk/langs/*.json.
from .langs import faq_table

FAQ: dict[str, dict[str, str]] = faq_table()
