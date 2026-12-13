"""
cogs/moderation_cog.py
───────────────────────
Features
--------
• Message activity tracking — counts messages per user per hour (NOT content).
  Used for graphs (24h / 12h / 7d) and a 7-day leaderboard.
  Data auto-expires after 7 days via a MongoDB TTL index — no manual cleanup
  job needed; whatever is older than 7 days is simply gone.
• NSFW word filter — scans new messages AND edits. If a match is found, the
  bot waits NSFW_DELETE_DELAY seconds, then deletes the message. No warn/mute/
  ban commands, no logging — deletion is silent.

Requirements
------------
• "Message Content Intent" MUST be enabled in the Discord Developer Portal
  and in your bot's `intents` (intents.message_content = True), or the NSFW
  filter will not see any message text.
• matplotlib must be installed for graphs to work (pip install matplotlib).
• Prefix commands assume your bot's command_prefix is already set to "A!"
  in your main bot file — this cog doesn't set it.

Commands — open to everyone, no permission requirement
--------------------------------------------------------
/moderation graph        user  period(24h/12h/7d)   → activity chart (image)
/moderation leaderboard  limit                        → top users, last 7 days
A!mg <hours> [@user]  (alias: A!messagegraph)         → activity chart, any
                                                          custom hour window
A!mlb [limit]  (alias: A!mleaderboard)                → top users, last 7 days

Graphs are dark-themed and shown in IST (Asia/Kolkata). Windows of 48h or
less show one bar per hour with an hourly-labelled x-axis; longer windows
roll up into daily bars. Data is still stored/queried in UTC internally —
only the display is converted.
"""

import asyncio
import io
import logging
import re
import sys
from collections import deque
from datetime import datetime, timedelta, timezone
from typing import Optional
from zoneinfo import ZoneInfo

import discord
from discord import app_commands
from discord.ext import commands

try:
    import matplotlib
    matplotlib.use("Agg")  # headless, no display needed
    import matplotlib.pyplot as plt
    import matplotlib.dates as mdates
    MPL_OK = True
except ImportError:
    MPL_OK = False
    print("[moderation_cog] matplotlib not installed — /moderation graph disabled.", file=sys.stderr)

import db as _db

def _col():
    return _db.get_db()

# ═══════════════════════════════════════════════════════════════════════════
# NSFW WORD LIST — edit freely. Case-insensitive, whole-word match (so
# "class" won't match "ass"). Add/remove words as needed; the regex below
# rebuilds automatically from this set.
# ═══════════════════════════════════════════════════════════════════════════
NSFW_WORDS_EN = {
    "porn", "pornography", "nsfw", "hentai", "xxx", "camgirl", "camwhore",
    "sext", "sexting", "cumshot", "blowjob", "handjob", "deepthroat",
    "anal", "boobs", "titties", "titjob", "nudes", "onlyfans", "creampie",
    "gangbang", "bukkake", "milf", "dildo", "vibrator", "masturbate",
    "masturbation", "orgasm", "jerkoff", "jackoff", "cumming", "rimjob",
    "fisting", "bondage", "bdsm", "fetish", "escort", "prostitute",
    "stripper", "webcam", "livecam", "fuck", "fucking", "fucked", "motherfucker",
    "shit", "bullshit", "bitch", "asshole", "dick", "cock", "pussy",
    "cunt", "slut", "whore", "twat", "wank", "nigger", "nigga", "faggot",
    "retard", "rape", "raping",
}

# Hindi profanity — romanized/Hinglish spellings (most Discord messages in
# Hindi are typed in Latin script) plus native Devanagari forms.
NSFW_WORDS_HI_ROMAN = {
    "chutiya", "chutiye", "chutiyapa", "madarchod", "mc", "bhenchod",
    "behenchod", "bc", "randi", "randi ka", "gandu", "gaand", "gand",
    "gandmasti", "lund", "lauda", "laude", "lauda lasan", "bhosda",
    "bhosdi", "bhosdike", "bhosdiwala", "chodu", "chod", "chodna",
    "harami", "haramzada", "haramzadi", "kutiya", "kutta", "kamina",
    "kamini", "saala", "saali", "raand", "suar", "gashti", "tatti",
    "chinal", "bhadwa", "bhadwe", "bur", "choot", "chut", "chutad",
}
NSFW_WORDS_HI_DEVANAGARI = {
    "चूतिया", "मादरचोद", "भेनचोद", "बहनचोद", "रंडी", "गांडू", "गांड",
    "लंड", "लौड़ा", "भोसड़ी", "भोसड़ीके", "चोद", "हरामी", "हरामज़ादा",
    "कुत्ता", "कुतिया", "कमीना", "साला", "साली", "सुअर", "चूत", "छिनाल",
}

NSFW_WORDS = NSFW_WORDS_EN | NSFW_WORDS_HI_ROMAN | NSFW_WORDS_HI_DEVANAGARI
# NOTE: this is a starter list, not exhaustive, in either language. Expand
# freely — just add/remove entries in the sets above; the regex rebuilds
# automatically from whatever NSFW_WORDS ends up containing.

NSFW_DELETE_DELAY = 7  # seconds to wait after (re)detecting a match before deleting


_DEVANAGARI_CHAR = re.compile(r"[\u0900-\u097F]")


def _build_nsfw_regex(words: set) -> "re.Pattern":
    """
    Latin-script words use standard \\b word boundaries.
    Devanagari words CANNOT use \\b — Python's \\w doesn't count vowel-sign
    combining marks (matras) as word characters, so \\b lands mid-word and
    silently fails to match. Instead, Devanagari words are bounded by
    "not another Devanagari character" via lookaround.
    """
    latin_words = [w for w in words if not _DEVANAGARI_CHAR.search(w)]
    deva_words  = [w for w in words if _DEVANAGARI_CHAR.search(w)]

    parts = []
    if latin_words:
        escaped = sorted((re.escape(w) for w in latin_words), key=len, reverse=True)
        parts.append(r"\b(?:" + "|".join(escaped) + r")\b")
    if deva_words:
        escaped = sorted((re.escape(w) for w in deva_words), key=len, reverse=True)
        parts.append(
            r"(?<![\u0900-\u097F])(?:" + "|".join(escaped) + r")(?![\u0900-\u097F])"
        )
    return re.compile("|".join(parts), re.IGNORECASE)


NSFW_REGEX = _build_nsfw_regex(NSFW_WORDS)

# ── Activity bucket settings ─────────────────────────────────────────────────
RETENTION_DAYS = 7
RETENTION_SECONDS = RETENTION_DAYS * 24 * 3600
MAX_GRAPH_HOURS = RETENTION_DAYS * 24  # can't graph further back than data is kept

# At or under this many hours, the graph shows one bar PER HOUR with an
# hourly x-axis. Above it, bars roll up to one-per-day for readability.
GRAPH_HOURLY_THRESHOLD = 48

# Discord dark-theme palette for graphs
GRAPH_BG      = "#1e1f22"
GRAPH_PLOT_BG = "#2b2d31"
GRAPH_BAR     = "#5865F2"
GRAPH_BAR_EDGE = "#7983f5"
GRAPH_TEXT    = "#dcddde"
GRAPH_GRID    = "#404249"

IST = ZoneInfo("Asia/Kolkata")


def _to_ist_naive(dt: datetime) -> datetime:
    """
    Convert a stored (UTC) bucket timestamp to IST wall-clock time for
    display. Storage/querying stays in UTC — only the graph reads through
    this. Returns a naive datetime so matplotlib doesn't re-convert it.
    """
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(IST).replace(tzinfo=None)


# ── DB helpers ────────────────────────────────────────────────────────────────

def _hour_floor(dt: datetime) -> datetime:
    return dt.replace(minute=0, second=0, microsecond=0)


async def _track_message(guild_id: int, user_id: int) -> None:
    hour_start = _hour_floor(datetime.now(timezone.utc))
    await _col().mod_activity_hourly.update_one(
        {"guild_id": guild_id, "user_id": user_id, "hour_start": hour_start},
        {"$inc": {"count": 1}},
        upsert=True,
    )


async def _get_user_buckets(guild_id: int, user_id: int, since: datetime) -> list[dict]:
    cursor = _col().mod_activity_hourly.find(
        {"guild_id": guild_id, "user_id": user_id, "hour_start": {"$gte": since}}
    ).sort("hour_start", 1)
    return await cursor.to_list(length=None)


async def _get_leaderboard(guild_id: int, limit: int) -> list[dict]:
    pipeline = [
        {"$match": {"guild_id": guild_id}},
        {"$group": {"_id": "$user_id", "total": {"$sum": "$count"}}},
        {"$sort": {"total": -1}},
        {"$limit": limit},
    ]
    cursor = _col().mod_activity_hourly.aggregate(pipeline)
    return await cursor.to_list(length=None)


def _apply_dark_theme(fig, ax) -> None:
    fig.patch.set_facecolor(GRAPH_BG)
    ax.set_facecolor(GRAPH_PLOT_BG)
    ax.tick_params(colors=GRAPH_TEXT, labelsize=9)
    ax.xaxis.label.set_color(GRAPH_TEXT)
    ax.yaxis.label.set_color(GRAPH_TEXT)
    ax.title.set_color("#ffffff")
    for spine in ax.spines.values():
        spine.set_color(GRAPH_GRID)
    ax.grid(axis="y", color=GRAPH_GRID, alpha=0.6, linewidth=0.6)
    ax.set_axisbelow(True)


async def _render_activity_graph(guild_id: int, target, hours: int):
    """
    Build a dark-themed activity chart for `target` over the last `hours`
    hours. Returns (discord.File, total_messages), or (None, 0) if there's
    no tracked data in that window.

    hours <= GRAPH_HOURLY_THRESHOLD -> one bar per hour, hourly x-axis ticks.
    hours >  GRAPH_HOURLY_THRESHOLD -> rolled up into one bar per day.
    """
    now = datetime.now(timezone.utc)
    since = now - timedelta(hours=hours)
    buckets = await _get_user_buckets(guild_id, target.id, since)
    if not buckets:
        return None, 0

    hourly = hours <= GRAPH_HOURLY_THRESHOLD
    if hourly:
        x = [_to_ist_naive(b["hour_start"]) for b in buckets]
        y = [b["count"] for b in buckets]
    else:
        # roll up by IST calendar day, not UTC day, so "daily" bars match
        # what the day actually looked like in IST
        daily: dict[str, int] = {}
        for b in buckets:
            ist_dt = _to_ist_naive(b["hour_start"])
            day_key = ist_dt.strftime("%Y-%m-%d")
            daily[day_key] = daily.get(day_key, 0) + b["count"]
        x = [datetime.strptime(k, "%Y-%m-%d") for k in daily.keys()]
        y = list(daily.values())

    fig_width = max(8, min(22, len(x) * 0.35))
    fig, ax = plt.subplots(figsize=(fig_width, 4.5))
    _apply_dark_theme(fig, ax)

    bar_width = 0.03 if hourly else 0.7
    ax.bar(x, y, width=bar_width, color=GRAPH_BAR, edgecolor=GRAPH_BAR_EDGE, linewidth=0.6)

    total = sum(y)
    ax.set_title(f"{target.display_name} — messages (last {hours}h, IST)",
                 fontsize=13, fontweight="bold")
    ax.set_ylabel("Messages")

    if hourly:
        ax.xaxis.set_major_locator(mdates.HourLocator(interval=1))
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M"))
    else:
        ax.xaxis.set_major_locator(mdates.DayLocator(interval=1))
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %d"))

    fig.autofmt_xdate(rotation=45)
    fig.tight_layout()

    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=140, facecolor=fig.get_facecolor())
    plt.close(fig)
    buf.seek(0)

    return discord.File(buf, filename="activity.png"), total


async def _build_leaderboard_embed(guild: discord.Guild, limit: int) -> Optional[discord.Embed]:
    rows = await _get_leaderboard(guild.id, limit)
    if not rows:
        return None

    lines = []
    for i, row in enumerate(rows, start=1):
        member = guild.get_member(int(row["_id"]))
        name = member.display_name if member else f"`{row['_id']}`"
        lines.append(f"**{i}.** {name} — {row['total']} messages")

    return discord.Embed(
        title="📊 Message Leaderboard (last 7 days)",
        description="\n".join(lines),
        colour=0x5865F2,
    )


# ── Snipe settings ───────────────────────────────────────────────────────────
SNIPE_LIMIT = 10          # deleted / edited messages remembered per channel
SNIPE_TTL_SECONDS = 3600  # forgotten after 1 hour


class ModerationCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self._pending_checks: dict[int, asyncio.Task] = {}
        # channel_id -> newest-first entries. Kept in memory only, never in
        # the database, so a restart clears everything.
        self._deleted: dict[int, deque] = {}
        self._edited: dict[int, deque] = {}
        self._no_snipe: set[int] = set()  # ids removed by `purge`

    async def cog_load(self):
        # TTL index: any bucket doc auto-deletes RETENTION_SECONDS after its
        # hour_start. This alone satisfies "delete day 1's data once we hit
        # day 8" — Mongo handles it in the background, no cron needed.
        await _col().mod_activity_hourly.create_index(
            "hour_start", expireAfterSeconds=RETENTION_SECONDS
        )

    def cog_unload(self):
        for task in self._pending_checks.values():
            task.cancel()

    # ── Listeners ────────────────────────────────────────────────────────────

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.author.bot or not message.guild:
            return
        await _track_message(message.guild.id, message.author.id)
        self._schedule_nsfw_check(message.id, message.channel.id)

    @commands.Cog.listener()
    async def on_message_edit(self, before: discord.Message, after: discord.Message):
        if after.author.bot or not after.guild:
            return
        if before.content == after.content:
            return  # e.g. embed-only edit, nothing new to scan
        # Never keep text the word filter would remove.
        if not NSFW_REGEX.search(before.content):
            self._remember(self._edited, before, after=after.content, url=after.jump_url)
        self._schedule_nsfw_check(after.id, after.channel.id)

    @commands.Cog.listener()
    async def on_message_delete(self, message: discord.Message):
        # Only fires for messages the bot saw since it last started.
        if message.id in self._no_snipe:
            self._no_snipe.discard(message.id)
            return
        if message.author.bot or not message.guild:
            return
        if NSFW_REGEX.search(message.content):
            return  # otherwise snipe would repost what the filter deleted
        self._remember(self._deleted, message)

    @commands.Cog.listener()
    async def on_bulk_message_delete(self, messages: list[discord.Message]):
        self._no_snipe.difference_update(m.id for m in messages)

    # ── Snipe internals ─────────────────────────────────────────────────────

    def _remember(self, store: dict, message: discord.Message, **extra):
        store.setdefault(message.channel.id, deque(maxlen=SNIPE_LIMIT)).appendleft({
            "author": message.author.display_name,
            "avatar": message.author.display_avatar.url,
            "content": message.content,
            "files": [(a.filename, a.proxy_url) for a in message.attachments],
            "stickers": [s.name for s in message.stickers],
            "at": datetime.now(timezone.utc),
            **extra,
        })

    async def _show_snipe(self, ctx: commands.Context, store: dict, number: int, kind: str):
        cutoff = datetime.now(timezone.utc) - timedelta(seconds=SNIPE_TTL_SECONDS)
        entries = [e for e in store.get(ctx.channel.id, ()) if e["at"] > cutoff]
        if not entries:
            await ctx.send(f"There's no recently {kind} message here.")
            return
        if not 1 <= number <= len(entries):
            await ctx.send(f"Pick a number from 1 to {len(entries)}.")
            return

        entry = entries[number - 1]
        embed = discord.Embed(colour=0x5865F2, timestamp=entry["at"])
        embed.set_author(name=entry["author"], icon_url=entry["avatar"])
        if "after" in entry:
            embed.add_field(name="Before", value=entry["content"][:1024] or "*empty*", inline=False)
            embed.add_field(name="After", value=entry["after"][:1024] or "*empty*", inline=False)
            embed.add_field(name="\u200b", value=f"[Jump to message]({entry['url']})", inline=False)
        else:
            embed.description = entry["content"][:4096] or "*no text*"
            if entry["files"]:
                links = "\n".join(f"[{name}]({url})" for name, url in entry["files"])
                embed.add_field(name="Attachments", value=links[:1024], inline=False)
                embed.set_image(url=entry["files"][0][1])
            if entry["stickers"]:
                embed.add_field(name="Stickers", value=", ".join(entry["stickers"]), inline=False)
        embed.set_footer(text=f"{number}/{len(entries)} • {kind}")
        await ctx.send(embed=embed)

    # ── Snipe commands ──────────────────────────────────────────────────────

    @commands.command(name="snipe")
    @commands.guild_only()
    async def snipe(self, ctx: commands.Context, number: int = 1):
        """Show a recently deleted message in this channel."""
        await self._show_snipe(ctx, self._deleted, number, "deleted")

    @commands.command(name="editsnipe", aliases=["esnipe"])
    @commands.guild_only()
    async def editsnipe(self, ctx: commands.Context, number: int = 1):
        """Show what a recently edited message said before."""
        await self._show_snipe(ctx, self._edited, number, "edited")

    @commands.command(name="clearsnipe", aliases=["csnipe"])
    @commands.guild_only()
    @commands.has_permissions(manage_messages=True)
    async def clearsnipe(self, ctx: commands.Context):
        """Forget this channel's deleted and edited messages."""
        self._deleted.pop(ctx.channel.id, None)
        self._edited.pop(ctx.channel.id, None)
        await ctx.send("🧹 Snipe history cleared for this channel.")

    # ── Channel clean-up commands ───────────────────────────────────────────

    @commands.command(name="purge", aliases=["clear"])
    @commands.guild_only()
    @commands.has_permissions(manage_messages=True)
    @commands.bot_has_permissions(manage_messages=True, read_message_history=True)
    async def purge(self, ctx: commands.Context, amount: int,
                    member: Optional[discord.Member] = None):
        """Delete messages from the last `amount` (1-100), optionally one member's."""
        if not 1 <= amount <= 100:
            await ctx.send("Choose a number from 1 to 100.")
            return

        def wanted(message: discord.Message) -> bool:
            if member is not None and message.author.id != member.id:
                return False
            self._no_snipe.add(message.id)
            return True

        deleted = await ctx.channel.purge(limit=amount, before=ctx.message, check=wanted)
        self._no_snipe.add(ctx.message.id)
        try:
            await ctx.message.delete()
        except discord.HTTPException:
            pass
        await ctx.send(f"🧹 Deleted **{len(deleted)}** message(s).", delete_after=5)

    @commands.command(name="slowmode", aliases=["slow"])
    @commands.guild_only()
    @commands.has_permissions(manage_channels=True)
    @commands.bot_has_permissions(manage_channels=True)
    async def slowmode(self, ctx: commands.Context, seconds: int):
        """Set this channel's slowmode. 0 turns it off."""
        if not 0 <= seconds <= 21600:
            await ctx.send("Choose a number of seconds from 0 to 21600 (6 hours).")
            return
        await ctx.channel.edit(slowmode_delay=seconds)
        await ctx.send(f"🐢 Slowmode set to **{seconds}s**." if seconds else "Slowmode turned off.")

    async def cog_command_error(self, ctx: commands.Context, error: commands.CommandError):
        if isinstance(error, (commands.MissingPermissions, commands.BotMissingPermissions)):
            who = "I need" if isinstance(error, commands.BotMissingPermissions) else "You need"
            perms = ", ".join(p.replace("_", " ").title() for p in error.missing_permissions)
            await ctx.send(f"❌ {who} **{perms}** for that.")
        elif isinstance(error, (commands.MissingRequiredArgument, commands.BadArgument)):
            await ctx.send(f"❌ Check the command: `{ctx.clean_prefix}help {ctx.command.name}`")
        elif isinstance(error, commands.NoPrivateMessage):
            await ctx.send("❌ This command only works in a server.")
        else:  # keep other errors visible in the console
            logging.getLogger(__name__).error("Command %s failed", ctx.command, exc_info=error)

    # ── NSFW filter internals ───────────────────────────────────────────────

    def _schedule_nsfw_check(self, message_id: int, channel_id: int):
        existing = self._pending_checks.get(message_id)
        if existing and not existing.done():
            existing.cancel()  # a fresh edit resets the 7s clock
        task = asyncio.create_task(self._delayed_nsfw_check(message_id, channel_id))
        self._pending_checks[message_id] = task

    async def _delayed_nsfw_check(self, message_id: int, channel_id: int):
        try:
            await asyncio.sleep(NSFW_DELETE_DELAY)

            channel = self.bot.get_channel(channel_id)
            if channel is None:
                return
            try:
                msg = await channel.fetch_message(message_id)
            except (discord.NotFound, discord.Forbidden):
                return  # already deleted, or we lost access

            if NSFW_REGEX.search(msg.content):
                try:
                    await msg.delete()
                except (discord.NotFound, discord.Forbidden):
                    pass
        except asyncio.CancelledError:
            pass
        finally:
            self._pending_checks.pop(message_id, None)

    # ── Prefix command: A!mg <hours> [@user]  (alias A!messagegraph) ──────────

    @commands.command(name="mg", aliases=["messagegraph"])
    async def messagegraph_prefix(
        self,
        ctx: commands.Context,
        hours: int,
        member: Optional[discord.Member] = None,
    ):
        if not MPL_OK:
            await ctx.send("⚠️ matplotlib isn't installed on the bot host, so graphs are unavailable.")
            return
        if hours <= 0:
            await ctx.send("Hours must be a positive number.")
            return
        if hours > MAX_GRAPH_HOURS:
            await ctx.send(
                f"Activity data is only kept for {RETENTION_DAYS} days "
                f"({MAX_GRAPH_HOURS}h) — showing the full window instead."
            )
            hours = MAX_GRAPH_HOURS

        target = member or ctx.author
        async with ctx.typing():
            file, total = await _render_activity_graph(ctx.guild.id, target, hours)

        if file is None:
            await ctx.send(f"No tracked activity for **{target.display_name}** in the last {hours}h.")
            return

        await ctx.send(
            content=f"**{total}** messages from **{target.display_name}** (last {hours}h):",
            file=file,
        )

    # ── Slash commands — open to everyone ─────────────────────────────────────

    grp = app_commands.Group(
        name="moderation",
        description="Message activity graphs and leaderboard",
    )

    @grp.command(name="graph", description="Show a message-activity graph for a user.")
    @app_commands.describe(user="User to graph (defaults to you)", period="Time range")
    @app_commands.choices(period=[
        app_commands.Choice(name="Last 24 hours", value="24h"),
        app_commands.Choice(name="Last 12 hours", value="12h"),
        app_commands.Choice(name="Last 7 days", value="7d"),
    ])
    async def graph(
        self,
        interaction: discord.Interaction,
        period: app_commands.Choice[str],
        user: Optional[discord.User] = None,
    ):
        if not MPL_OK:
            await interaction.response.send_message(
                "⚠️ matplotlib isn't installed on the bot host, so graphs are unavailable.",
                ephemeral=True,
            )
            return

        await interaction.response.defer()
        target = user or interaction.user
        hours = {"24h": 24, "12h": 12, "7d": 168}[period.value]

        file, total = await _render_activity_graph(interaction.guild_id, target, hours)
        if file is None:
            await interaction.followup.send(
                f"No tracked activity for **{target.display_name}** in that window."
            )
            return

        await interaction.followup.send(
            content=f"**{total}** messages from **{target.display_name}** ({period.name.lower()}):",
            file=file,
        )

    @grp.command(name="leaderboard", description="Top users by message count (last 7 days).")
    @app_commands.describe(limit="How many users to show (default 10, max 25)")
    async def leaderboard(self, interaction: discord.Interaction, limit: Optional[int] = 10):
        limit = max(1, min(limit or 10, 25))
        await interaction.response.defer()

        embed = await _build_leaderboard_embed(interaction.guild, limit)
        if embed is None:
            await interaction.followup.send("No tracked activity yet.")
            return
        await interaction.followup.send(embed=embed)

    # ── Prefix command: A!mlb [limit]  (alias A!mleaderboard) ──────────────────

    @commands.command(name="mlb", aliases=["mleaderboard"])
    async def leaderboard_prefix(self, ctx: commands.Context, limit: Optional[int] = 10):
        limit = max(1, min(limit or 10, 25))

        embed = await _build_leaderboard_embed(ctx.guild, limit)
        if embed is None:
            await ctx.send("No tracked activity yet.")
            return
        await ctx.send(embed=embed)


async def setup(bot: commands.Bot):
    await bot.add_cog(ModerationCog(bot))
