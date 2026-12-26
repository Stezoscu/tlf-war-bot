import asyncio
import os
import time
from pathlib import Path

import discord
from discord.ext import commands
from constants import GUILD_ID, ITEM_THRESHOLD_FILE

# Import all slash commands
from commands.warpredict import warpredict, autopredict
from commands.perks import check_gear_perk, list_gear_perks, check_job_perk, list_jobs, list_job_perks
from commands.points import set_points_buy, set_points_sell, check_points_price
from commands.items import check_item_price, item_price_graph, add_tracked_item_command, remove_tracked_item_command, list_tracked_items_command, set_item_threshold
from utils import finance, dashboard
from commands.dashboard import dashboard as dashboard_command, marketoverlay
from commands.bank import bank_history, deposit, withdraw, check_statement, loan_summary, bank_adjust
from commands.trains_tracker import set_trains_data_command, view_trains_data, add_received_trains
from commands.trains_auto_checker import start_train_log_checker
from commands.happy_insurance import view_insurance_timestamp, view_active_insurance, view_insurance_log
from commands.check_shoplifting_alerts import check_shoplifting_alerts

# Import utility functions and background tasks
from utils.thresholds import post_threshold_summary
from utils.charts import post_hourly_point_graph
from utils.tracked_items import initialise_combined_tracked_file
from utils.bank import initialise_bank_file
from utils.trains_tracker import initialise_train_file
from utils.happy_insurance import initialise_happy_insurance_file, _initialise_log_file
from utils.check_loops import start_loops  # This will start all loops and inject bot
from utils.shoplifting import monitor_shoplifting

intents = discord.Intents.default()
intents.message_content = True
from utils.api import client
from utils.database import initialise
from utils.auctions import collect
from utils.auction_live import Worker
from utils.auction_analysis import run as run_analysis
from commands.auctions import COMMANDS as auction_commands
from commands.market import COMMANDS as market_commands
from commands.discovery import findequipment
from commands.auction_watch import auctionwatch, deliver
from commands.opportunities import COMMANDS as opportunity_commands
from commands.opportunity_alerts import opportunityalerts, sender
from commands.auction_search import findauction, remindertest
from commands.portfolio import portfolio, tradeplan, today
from commands.ledger import ledger_command
from utils.opportunity_store import run as run_opportunities
from utils.auction_watch import run as run_watches
from commands.valuation import valuation
from utils.live_market import run as run_market
from utils.active_index import active

VERSION = Path(__file__).with_name("VERSION").read_text(encoding="utf-8").strip()


class MarketBot(commands.Bot):
    pool = None
    auction_task = None

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.live = Worker()
        self.analysis_task = None
        self.market_task = None
        self.index_task = None
        self.watch_task = None
        self.opportunity_task = None
        self.finance_task = None
        self.dashboard = None

    async def setup_hook(self):
        self.pool = await initialise()
        if self.pool and os.getenv("AUCTION_BACKFILL_ENABLED") == "1":
            self.auction_task = asyncio.create_task(collect(self.pool))
        self.live.start(self.pool)
        if self.pool and not self.analysis_task:
            self.dashboard = await dashboard.start(self.pool)
            self.finance_task = asyncio.create_task(finance.monitor(self.pool))
            self.analysis_task = asyncio.create_task(run_analysis(self.pool))
            self.market_task = asyncio.create_task(run_market(self.pool))
            self.index_task = asyncio.create_task(active.run())
            self.watch_task = asyncio.create_task(run_watches(self, deliver))
            self.opportunity_task = asyncio.create_task(run_opportunities(self.pool,sender(self)))

    async def close(self):
        if self.index_task:
            self.index_task.cancel()
            await asyncio.gather(self.index_task, return_exceptions=True)
        if self.dashboard:
            self.dashboard.check.cancel()
            await asyncio.gather(self.dashboard.check,return_exceptions=True)
            await self.dashboard.runner.cleanup()
        if self.finance_task:
            self.finance_task.cancel()
            await asyncio.gather(self.finance_task, return_exceptions=True)
        if self.opportunity_task:
            self.opportunity_task.cancel()
            await asyncio.gather(self.opportunity_task, return_exceptions=True)
        if self.watch_task:
            self.watch_task.cancel()
            await asyncio.gather(self.watch_task, return_exceptions=True)
        if self.market_task:
            self.market_task.cancel()
            await asyncio.gather(self.market_task, return_exceptions=True)
        if self.analysis_task:
            self.analysis_task.cancel()
            await asyncio.gather(self.analysis_task, return_exceptions=True)
        await self.live.close()
        if self.auction_task:
            self.auction_task.cancel()
            await asyncio.gather(self.auction_task, return_exceptions=True)
        await client.close()
        if self.pool:
            await self.pool.close()
        await super().close()

bot = MarketBot(command_prefix="!", intents=intents)
startup_lock = asyncio.Lock()
started = False

@discord.app_commands.command(name="health", description="Market bot version and connectivity")
async def health(interaction: discord.Interaction):
    await interaction.response.defer(ephemeral=True)
    db = "Not configured"
    if bot.pool:
        try:
            async with bot.pool.acquire(timeout=5) as conn:
                await conn.fetchval("SELECT 1")
            db = "Connected"
        except Exception:
            db = "Unavailable"
    auction = "Disabled"
    if bot.pool:
        try:
            async with bot.pool.acquire(timeout=5) as conn:
                state = await conn.fetchrow("SELECT pages, complete, last_error FROM auction_backfill WHERE id=1")
                rows = await conn.fetch("SELECT * FROM auction_live_state ORDER BY stream")
            auction = f"Historical {state['pages']} pages; " + ("complete" if state['complete'] else "enabled" if os.getenv("AUCTION_BACKFILL_ENABLED") == "1" else "disabled")
            if state['last_error']:
                auction += " | historical error recorded"
            auction += "\n" + bot.live.health(rows)
        except Exception:
            auction = "Unavailable"
    age = "No successful request" if client.last_success is None else f"{int(time.time()-client.last_success)} seconds ago"
    await interaction.followup.send(
        f"Market Intelligence v{VERSION} | PostgreSQL: {db} | Last Torn success: {age}\n"
        f"Suspended credentials: {len(client.rejected_keys)} | {bot.live.summary()}\n"
        f"Auctions: {auction}", ephemeral=True)



@bot.event
async def on_ready():
    global started
    async with startup_lock:
        if started:
            return
        guild = discord.Object(id=GUILD_ID)
        bot.tree.clear_commands(guild=guild)
        # Register all commands with the guild
        bot.tree.add_command(warpredict, guild=guild)
        bot.tree.add_command(autopredict, guild=guild)
        bot.tree.add_command(check_gear_perk, guild=guild)
        bot.tree.add_command(list_gear_perks, guild=guild)
        bot.tree.add_command(check_job_perk, guild=guild)
        bot.tree.add_command(list_jobs, guild=guild)
        bot.tree.add_command(list_job_perks, guild=guild)
        bot.tree.add_command(set_points_buy, guild=guild)
        bot.tree.add_command(set_points_sell, guild=guild)
        bot.tree.add_command(check_points_price, guild=guild)
        bot.tree.add_command(set_item_threshold, guild=guild)
        bot.tree.add_command(check_item_price, guild=guild)
        bot.tree.add_command(item_price_graph, guild=guild)
        bot.tree.add_command(add_tracked_item_command, guild=guild)
        bot.tree.add_command(remove_tracked_item_command, guild=guild)
        bot.tree.add_command(list_tracked_items_command, guild=guild)
        bot.tree.add_command(deposit, guild=guild)
        bot.tree.add_command(withdraw, guild=guild)
        bot.tree.add_command(check_statement, guild=guild)
        bot.tree.add_command(loan_summary, guild=guild)
        bot.tree.add_command(bank_adjust, guild=guild)
        bot.tree.add_command(set_trains_data_command, guild=guild)
        bot.tree.add_command(view_trains_data, guild=guild)
        bot.tree.add_command(add_received_trains, guild=guild)
        bot.tree.add_command(view_insurance_timestamp, guild=guild)
        bot.tree.add_command(view_active_insurance, guild=guild)
        bot.tree.add_command(view_insurance_log, guild=guild)
        bot.tree.add_command(check_shoplifting_alerts, guild=guild)

        # 💥 One-time force clear existing commands to ensure freshness
        
        bot.tree.add_command(health, guild=guild)
        for command in (*auction_commands, *market_commands, findequipment, valuation, auctionwatch, *opportunity_commands,
                        opportunityalerts, ledger_command, bank_history, portfolio, tradeplan, dashboard_command, marketoverlay, today, findauction, remindertest):
            bot.tree.add_command(command, guild=guild)
        synced = await bot.tree.sync(guild=guild)
        print(f"🔁 Force-synced {len(synced)} commands to guild {guild.id}")

        # Perform startup tasks
        initialise_combined_tracked_file()
        initialise_bank_file()
        initialise_train_file()
        initialise_happy_insurance_file()
        _initialise_log_file()

        try:
            await post_threshold_summary(bot)
        except Exception as exc:
            print(f"Threshold summary failed: {type(exc).__name__}")
        post_hourly_point_graph.start(bot)

        # Start background loops
        start_loops(bot)
        bot.train_loop = start_train_log_checker(bot)
        monitor_shoplifting.start(bot)

        started = True
        print(f"Market Intelligence v{VERSION} ready as {bot.user}")
       




if __name__ == "__main__":
    bot.run(os.getenv("BOT_TOKEN"))
