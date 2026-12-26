from constants import data_path
from utils.atomic import atomic_open
from utils.api import get_json
import asyncio
import discord
import os
import json
from discord.ext import tasks

TORN_API_KEY = os.getenv("TORN_API_KEY")
ALERT_FILE_PATH = data_path("shoplifting_last_alerted.json")

last_alerted = set()
first_run = True

# Create or load alert state
def load_alerted_shops():
    global last_alerted
    if os.path.exists(ALERT_FILE_PATH):
        with open(ALERT_FILE_PATH, "r") as f:
            try:
                last_alerted = set(json.load(f))
            except Exception as e:
                print(f"⚠️ Failed to load alert file: {e}")
                last_alerted = set()
    else:
        # Create file if missing
        with atomic_open(ALERT_FILE_PATH, "w") as f:
            json.dump([], f)

def save_alerted_shops():
    with atomic_open(ALERT_FILE_PATH, "w") as f:
        json.dump(list(last_alerted), f)

async def fetch_shoplifting_data():
    url = f"https://api.torn.com/torn/?selections=shoplifting&key={TORN_API_KEY}"
    return await get_json(url)

def get_vulnerable_shops(shop_data: dict):
    vulnerable = []
    for shop, security_list in shop_data.items():
        if security_list and all(s.get("disabled") for s in security_list):
            vulnerable.append(shop)
    return vulnerable

@tasks.loop(minutes=1)
async def monitor_shoplifting(bot):
    global first_run
    await bot.wait_until_ready()
    load_alerted_shops()

    channel = discord.utils.get(bot.get_all_channels(), name="shoplifting-alert")

    if first_run and channel:
        await channel.send("🟢 Shoplifting monitor is now online and checking every minute.")
        first_run = False

    try:
        data = await fetch_shoplifting_data()
        shop_data = data.get("shoplifting", {})
        vulnerable = get_vulnerable_shops(shop_data)


        for shop in vulnerable:
            if shop not in last_alerted:
                last_alerted.add(shop)
                if channel:
                    name = shop.replace("_", " ").title()
                    await channel.send(f"🛒 **{name}** is fully vulnerable — all security disabled!")

        # Clean up alert cache
        last_alerted.intersection_update(vulnerable)
        save_alerted_shops()

    except Exception as e:
        print(f"[Shoplifting Monitor] Error: {e}")