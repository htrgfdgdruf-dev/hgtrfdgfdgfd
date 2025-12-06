import aiohttp
from config import CRYPTOBOT_TOKEN

BASE_URL = "https://pay.crypt.bot/api/"


async def create_invoice_usdt(amount: float):
    url = BASE_URL + "createInvoice"
    headers = {"Crypto-Pay-API-Token": CRYPTOBOT_TOKEN}
    data = {"asset": "USDT", "amount": amount}

    async with aiohttp.ClientSession() as s:
        async with s.post(url, json=data, headers=headers) as r:
            return await r.json()


async def get_invoice_status(invoice_id: int):
    url = BASE_URL + f"getInvoices?invoice_ids={invoice_id}"
    headers = {"Crypto-Pay-API-Token": CRYPTOBOT_TOKEN}

    async with aiohttp.ClientSession() as s:
        async with s.get(url, headers=headers) as r:
            data = await r.json()

    try:
        return data["result"]["items"][0]["status"]
    except:
        return None