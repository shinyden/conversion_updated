"""
cogs/help_cog.py  —  Help command.

help              — Overview page
help <section>    — Jump to a section          (help loans)
help <command>    — Jump to a command's section (help loan, help ss)

Navigation: a dropdown lists every section, plus Home / Prev / Next buttons.
Only the person who ran the command can use them.

Editing
───────
All text lives in SECTIONS. Write `{p}` wherever the prefix goes; it is replaced
with the prefix the user actually typed. When you add a command, add it to the
right section and put its name in that section's "aliases".

Discord limits: 25 sections (dropdown), 25 fields per section,
1024 characters per field, 6000 per embed.
"""

from __future__ import annotations

from typing import Optional

import discord
from discord.ext import commands


# ─────────────────────────────────────────────────────────────────────────────
# Data
# ─────────────────────────────────────────────────────────────────────────────

SECTIONS: list[dict] = [
    # ── Tracker ──────────────────────────────────────────────────────────────
    {
        "key": "tracker", "name": "Tracker", "emoji": "📋",
        "color": discord.Color.gold(),
        "summary": "Catch and box tracking, profiles, fled logs",
        "aliases": ["profile", "pf", "check", "fled", "fled-logs", "cleardata"],
        "fields": [
            (
                "`{p}profile [@user]`  •  `{p}pf`",
                "Catch stats for today and all time.\n"
                "Buttons: **Box Stats**, **Type Stats**, **Region Stats**, "
                "**Pokémon List** (Today / All Time) and **Reset Data**.",
            ),
            (
                "`{p}check`  *(Manage Server)*",
                "Reply to a Pokétwo message to record it by hand. Works for "
                "catches, flees and box openings. Duplicates are skipped.",
            ),
            (
                "`{p}fled-logs <category> <#channel>`  *(Manage Server)*",
                "Send fled alerts for a category to a channel. A channel ID also works.\n"
                "Categories: `rares`, `regionals`, `event`\n"
                "e.g. `{p}fled-logs rares #rare-logs`",
            ),
            (
                "`{p}fled-logs list`  *(Manage Server)*",
                "Show where each category's fled alerts go.",
            ),
            (
                "`{p}cleardata @user`  *(Manage Server)*",
                "Delete one user's catch and box records. A user ID also works. "
                "Asks for confirmation.",
            ),
            (
                "`{p}cleardata`  *(Bot owner)*",
                "Delete **all** tracked data for this server. Asks you to confirm "
                "before anything is removed.",
            ),
        ],
    },

    # ── Stats ────────────────────────────────────────────────────────────────
    {
        "key": "stats", "name": "Leaderboards & Stats", "emoji": "🏆",
        "color": discord.Color.blurple(),
        "summary": "Leaderboards, server totals, category stats",
        "aliases": [
            "leaderboard", "lb", "serverstats", "ss", "catstat", "cs",
            "categorystat", "category",
        ],
        "fields": [
            (
                "`{p}leaderboard`  •  `{p}lb`",
                "Two dropdowns:\n"
                "**Board:** Catches, Shiny, Gigantamax, Box Openings\n"
                "**Time:** Today, All Time",
            ),
            (
                "`{p}lb <category>`",
                "Leaderboard for one category: `rares`, `regionals`, `event`.",
            ),
            (
                "`{p}serverstats`  •  `{p}ss`",
                "Server-wide catch and box totals, with Today / All Time buttons.",
            ),
            (
                "`{p}catstat <category>`  •  `{p}cs`  •  `{p}categorystat`",
                "Spawned, caught, fled and catch rate for a category.\n"
                "e.g. `{p}cs regionals`",
            ),
        ],
    },

    # ── Battles ──────────────────────────────────────────────────────────────
    {
        "key": "battle", "name": "Battles", "emoji": "⚔️",
        "color": discord.Color.red(),
        "summary": "Fight players or the bot, records and Elo",
        "aliases": ["battles", "bpf", "elo"],
        "fields": [
            (
                "`{p}battle @user [random|custom] [1-6] [>min<max]`",
                "Challenge someone. Default is `random` with 3 Pokémon, all Level 100.\n"
                "`>min<max` limits random teams by base stat total.\n"
                "e.g. `{p}battle @rival random 3 >590<700`",
            ),
            (
                "`{p}battle ai [1-6] [>min<max]`",
                "Fight the bot. Starts at once, random teams only.\n"
                "e.g. `{p}battle ai 6 >550`",
            ),
            (
                "`{p}battle add <name>, <name>, …`",
                "Build your team for a `custom` battle. It starts when both teams are full.",
            ),
            (
                "`{p}battle forfeit`",
                "Give up. Your opponent wins and the result is recorded.",
            ),
            (
                "`{p}battle cancel`",
                "Cancel a challenge or end a battle. Nothing is recorded. "
                "Trainers in it or Manage Messages only.",
            ),
            (
                "`{p}bpf [@user]`  •  `{p}bpf ai`",
                "Battle record and gym badges. `ai` shows the bot's own record.",
            ),
            (
                "`{p}elo [@user]`  •  `{p}elo lb`",
                "Elo rating, or the server's top 10. Only battles between players count.",
            ),
            (
                "During a battle",
                "Pick a move, **Switch** or **Pass Turn**. Switching uses your turn. "
                "You have 90s, after which your strongest move is used. "
                "Missing 2 turns in a row forfeits.",
            ),
        ],
    },

    # ── Gyms ─────────────────────────────────────────────────────────────────
    {
        "key": "gym", "name": "Gyms", "emoji": "🏟️",
        "color": discord.Color.orange(),
        "summary": "18 type gyms and badges",
        "aliases": ["gyms", "badge", "badges"],
        "fields": [
            (
                "`{p}gym`",
                "List all 18 gyms and which badges you have.",
            ),
            (
                "`{p}gym <type> [1-6]`",
                "Challenge a gym. Default team size is 3.\n"
                "e.g. `{p}gym fire 6`",
            ),
            (
                "`{p}gym add <name>, <name>, …`",
                "Submit your team. The battle starts when it is full. The leader "
                "builds a counter-team, and gets tougher as you earn badges.",
            ),
            (
                "`{p}gym list [@user]`",
                "Show someone's badges.",
            ),
            (
                "`{p}gym cancel`",
                "Cancel a challenge before the battle starts (challenger or Manage "
                "Messages). Once it has started, use `{p}battle forfeit`.",
            ),
        ],
    },

    # ── Loans ────────────────────────────────────────────────────────────────
    {
        "key": "loans", "name": "Loans", "emoji": "💰",
        "color": discord.Color.green(),
        "summary": "PokéCoin loans, repayments and interest",
        "aliases": ["loan"],
        "fields": [
            (
                "`{p}loan`",
                "Quick list of loan commands. `{p}loans` also works.",
            ),
            (
                "`{p}loan give @user`",
                "Opens a form: amount, interest, issue and due date, proof link, note.\n"
                "A user ID also works.",
            ),
            (
                "`{p}loan give @user <amount> [pc|pokecoins]`",
                "One-line version. Options: `--rate 5`, `--type flat|compound`, "
                "`--due YYYY-MM-DD`, `--proof <url>`, `--note \"text\"`\n"
                "e.g. `{p}loan give @ash 500 pc --rate 5 --due 2027-01-31`",
            ),
            (
                "`{p}loan pay <ID> [amount] [--note \"text\"]`",
                "Record a repayment. Leave out the amount to get a form.",
            ),
            (
                "`{p}loan mgive @user`  •  `{p}loan mpay <ID>`",
                "Older shortcuts that open the give and pay forms.",
            ),
            (
                "`{p}loan info <ID>`",
                "Full details and payment history, with payment and proof buttons.",
            ),
            (
                "`{p}loan proof <ID>`",
                "Attach proof with a form.",
            ),
            (
                "`{p}loan cancel <ID>`",
                "Cancel a loan. Lender or Manage Server only.",
            ),
            (
                "`{p}loan list [active|lent|borrowed|all]`",
                "Your loans. Shows active ones by default.",
            ),
            (
                "`{p}loan summary [@user]`",
                "Totals lent and borrowed. Viewing others needs Manage Server.",
            ),
            (
                "`{p}loan server [active|paid|all]`  *(Manage Server)*",
                "Every loan in the server.",
            ),
            (
                "`{p}loan reset all`  •  `{p}loan reset @user`  *(Bot owner)*",
                "Permanently delete loans, after confirmation.",
            ),
        ],
    },

    # ── Converter ────────────────────────────────────────────────────────────
    {
        "key": "converter", "name": "Converter", "emoji": "🔄",
        "color": discord.Color.og_blurple(),
        "summary": "Turn Components V2 messages into embeds",
        "aliases": ["convert", "c", "convertch", "cch"],
        "fields": [
            (
                "`{p}convert`  •  `{p}c`",
                "Reply to a Components V2 or forwarded message, or give its link or ID.",
            ),
            (
                "Right-click a message → Apps → **Convert to Embed**",
                "Same thing from the menu.",
            ),
            (
                "`{p}convertch list`  •  `{p}cch list`  *(Manage Server)*",
                "Show the auto-convert channels.",
            ),
            (
                "`{p}cch add <#channel> …`  *(Manage Server)*",
                "Turn auto-convert on in these channels and their threads.",
            ),
            (
                "`{p}cch remove <#channel> …`  •  `{p}cch rm`  *(Manage Server)*",
                "Turn auto-convert off in these channels.",
            ),
            (
                "`{p}cch clear`  *(Manage Server)*",
                "Empty the list. With no channels listed, auto-convert is **off**.",
            ),
        ],
    },

    # ── Event helper ─────────────────────────────────────────────────────────
    {
        "key": "events", "name": "Event Helper", "emoji": "🧰",
        "color": discord.Color.from_rgb(0, 180, 160),
        "summary": "Bingo quests and Pokémon ID lists",
        "aliases": ["event", "eh", "ehelp", "eventhelper", "bingo", "ids"],
        "fields": [
            (
                "`{p}eh`  •  `{p}eh status`  *(Manage Server)*",
                "Show which features are on. Also `{p}eventhelper`, `{p}ehelp`.",
            ),
            (
                "`{p}eh enable <feature …|all>`  *(Manage Server)*",
                "Turn features on. `on` also works.",
            ),
            (
                "`{p}eh disable <feature …|all>`  *(Manage Server)*",
                "Turn features off. `off` also works.",
            ),
            (
                "Features",
                "**bingo:** replies to Bingo cards with the non-catch quests and their cells\n"
                "**sync:** edits or deletes that reply when the card changes\n"
                "**ids:** adds 🆔 to Pokémon lists. React within 5 minutes to get the "
                "IDs in PC and mobile format",
            ),
        ],
    },

    # ── Emoji ────────────────────────────────────────────────────────────────
    {
        "key": "emoji", "name": "Emoji Extractor", "emoji": "😀",
        "color": discord.Color.yellow(),
        "summary": "Copy custom emojis into a server",
        "aliases": ["emojis", "extractemoji", "extractemojis"],
        "fields": [
            (
                "`{p}extractemoji`  •  `{p}extractemojis`",
                "Reply to a message (or give its link or ID), confirm, then enter the "
                "ID of the server to save to. If it is full, you are asked before the "
                "oldest emojis are deleted.",
            ),
            (
                "Right-click a message → Apps → **Extract Emojis**",
                "Same thing from the menu.",
            ),
            (
                "Requirements",
                "You and the bot both need **Manage Expressions** in the target server.",
            ),
        ],
    },

    # ── Repeat ───────────────────────────────────────────────────────────────
    {
        "key": "repeat", "name": "Repeating Messages", "emoji": "🔁",
        "color": discord.Color.dark_teal(),
        "summary": "Post a message on a timer",
        "aliases": ["repeats"],
        "fields": [
            (
                "`{p}repeat set <#channel> <number> <unit> <count|inf> <message>`",
                "One per channel, at least 30 seconds apart. Units: `s` `m` `h` `d`. "
                "`inf` or `0` means forever.\n"
                "e.g. `{p}repeat set #news 30 m 10 Read the rules!`",
            ),
            (
                "`{p}repeat pause <#channel>`  •  `{p}repeat resume <#channel>`",
                "Pause or resume one.",
            ),
            (
                "`{p}repeat remove <#channel>`",
                "Stop and delete it. `delete` and `stop` also work.",
            ),
            (
                "`{p}repeat status`  •  `{p}repeat list`",
                "Show this server's repeating messages.",
            ),
            (
                "`{p}repeat pauseall [server|all]`  •  `{p}repeat resumeall [server|all]`",
                "Pause or resume everything. `all` (every server) is bot owner only.",
            ),
            (
                "`{p}repeat globalstatus`  •  `{p}repeat gstatus`  *(Bot owner)*",
                "Show repeating messages in every server.",
            ),
            (
                "Permission and slash versions",
                "These need **Manage Server**. They are also available under `/repeat`.",
            ),
        ],
    },

    # ── Activity ─────────────────────────────────────────────────────────────
    {
        "key": "activity", "name": "Activity & Moderation", "emoji": "📈",
        "color": discord.Color.blue(),
        "summary": "Snipe, purge, message graphs, word filter",
        "aliases": [
            "mg", "messagegraph", "mlb", "mleaderboard", "moderation", "snipe",
            "editsnipe", "esnipe", "clearsnipe", "csnipe", "purge", "clear",
            "slowmode", "slow",
        ],
        "fields": [
            (
                "`{p}snipe [1-10]`",
                "Show a message deleted in this channel in the last hour. 1 is the newest.",
            ),
            (
                "`{p}editsnipe [1-10]`  •  `{p}esnipe`",
                "Show what an edited message said before.",
            ),
            (
                "`{p}clearsnipe`  •  `{p}csnipe`  *(Manage Messages)*",
                "Forget this channel's snipe history.",
            ),
            (
                "`{p}purge <1-100> [@user]`  •  `{p}clear`  *(Manage Messages)*",
                "Delete recent messages. With a user, only theirs from that many.",
            ),
            (
                "`{p}slowmode <seconds>`  •  `{p}slow`  *(Manage Channels)*",
                "Set slowmode for this channel. `0` turns it off.",
            ),
            (
                "`{p}mg <hours> [@user]`  •  `{p}messagegraph`",
                "Graph of messages sent, up to 168 hours (7 days), in IST.",
            ),
            (
                "`{p}mlb [limit]`  •  `{p}mleaderboard`",
                "Top chatters over the last 7 days. Default 10, max 25.",
            ),
            (
                "`/moderation graph`  •  `/moderation leaderboard`",
                "Slash versions. The graph offers 12h, 24h or 7 days.",
            ),
            (
                "NSFW filter (automatic)",
                "Messages and edits that match the word filter are deleted after 7 seconds.",
            ),
        ],
    },

    # ── Welcome ──────────────────────────────────────────────────────────────
    {
        "key": "welcome", "name": "Welcome & Leave", "emoji": "👋",
        "color": discord.Color.purple(),
        "summary": "Welcome cards, goodbyes, join roles (slash only)",
        "aliases": ["leave", "autorole"],
        "fields": [
            (
                "`/welcome set_welcome_channel`  •  `/welcome set_leave_channel`",
                "Choose where welcome and goodbye messages go.",
            ),
            (
                "`/welcome set_auto_role`",
                "Give every new member a role.",
            ),
            (
                "`/welcome add_special_role`  •  `/welcome remove_special_role`",
                "Set or remove a role for one particular user when they join.",
            ),
            (
                "`/welcome test_welcome`  •  `/welcome status`",
                "Send a test welcome, or view the current settings.",
            ),
            (
                "Permission",
                "These need **Manage Server** by default.",
            ),
        ],
    },

    # ── Admin ────────────────────────────────────────────────────────────────
    {
        "key": "admin", "name": "Server Tools", "emoji": "🛠️",
        "color": discord.Color.dark_grey(),
        "summary": "Roles, user info, avatars, server info",
        "aliases": [
            "roles", "roleadd", "roleremove", "rolelist", "userinfo", "serverinfo",
            "latency", "avatar", "av", "roleinfo",
        ],
        "fields": [
            (
                "`{p}avatar [@user]`  •  `{p}av`",
                "Show a full-size avatar.",
            ),
            (
                "`{p}roleinfo <role>`",
                "Details about a role.",
            ),
            (
                "`{p}latency`",
                "Check how fast the bot is responding.",
            ),
            (
                "`{p}roleadd @user <role name>`  *(Manage Roles)*",
                "Give a member a role. The bot owner can also use this.",
            ),
            (
                "`{p}roleremove @user <role name>`  *(Manage Roles)*",
                "Take a role away. The bot owner can also use this.",
            ),
            (
                "`{p}rolelist`",
                "All roles, highest first, with member counts.",
            ),
            (
                "`{p}userinfo <@user|ID|name>`",
                "Details about a member.",
            ),
            (
                "`{p}serverinfo`",
                "Details about this server.",
            ),
        ],
    },

    # ── Calculator ───────────────────────────────────────────────────────────
    {
        "key": "calc", "name": "Calculator", "emoji": "🧮",
        "color": discord.Color.from_rgb(120, 120, 130),
        "summary": "Button calculator or quick maths",
        "aliases": ["calculator", "math"],
        "fields": [
            (
                "`{p}calc`  •  `{p}calculator`",
                "Open a button calculator. It stops responding after 5 minutes.",
            ),
            (
                "`{p}calc <expression>`  •  `{p}math`",
                "Work out an expression. Supports `+ - * / % ( )`.\n"
                "e.g. `{p}calc (10 + 5) * 3`",
            ),
        ],
    },
]

# name/alias → page number (page 0 is the overview)
_LOOKUP: dict[str, int] = {
    name: page
    for page, sec in enumerate(SECTIONS, start=1)
    for name in (sec["key"], sec["name"].lower(), *sec["aliases"])
}


# ─────────────────────────────────────────────────────────────────────────────
# Embeds
# ─────────────────────────────────────────────────────────────────────────────

def _build_embed(page: int, prefix: str) -> discord.Embed:
    def fill(text: str) -> str:
        return text.replace("{p}", prefix)

    if page == 0:
        lines = [f"{s['emoji']} **{s['name']}**\n-# {s['summary']}" for s in SECTIONS]
        e = discord.Embed(
            title="📖 Help",
            description=(
                "Pick a section from the menu, or type "
                f"`{prefix}help <section or command>`.\n\n" + "\n".join(lines)
            ),
            color=discord.Color.blurple(),
        )
        e.set_footer(text="<required>  [optional]")
        return e

    sec = SECTIONS[page - 1]
    e = discord.Embed(title=f"{sec['emoji']} {sec['name']}", color=sec["color"])
    for name, value in sec["fields"]:
        e.add_field(name=fill(name), value=fill(value), inline=False)
    e.set_footer(text=f"Section {page}/{len(SECTIONS)}  •  <required>  [optional]")
    return e


# ─────────────────────────────────────────────────────────────────────────────
# View
# ─────────────────────────────────────────────────────────────────────────────

class _SectionSelect(discord.ui.Select):
    def __init__(self, current: int):
        super().__init__(
            placeholder="Choose a section…",
            row=0,
            options=[
                discord.SelectOption(
                    label=s["name"],
                    value=str(page),
                    emoji=s["emoji"],
                    description=s["summary"][:100],
                    default=page == current,
                )
                for page, s in enumerate(SECTIONS, start=1)
            ],
        )

    async def callback(self, interaction: discord.Interaction):
        await self.view.show(interaction, int(self.values[0]))


class HelpView(discord.ui.View):
    """page 0 = overview, pages 1..N = SECTIONS[page - 1]."""

    def __init__(self, author_id: int, prefix: str, page: int = 0):
        super().__init__(timeout=180)
        self.author_id = author_id
        self.prefix = prefix
        self.page = page
        self.message: Optional[discord.Message] = None
        self._rebuild()

    def _rebuild(self):
        self.clear_items()
        self.add_item(_SectionSelect(self.page))
        self._add_button("🏠 Home", 0, disabled=self.page == 0)
        self._add_button("◀ Prev", self.page - 1, disabled=self.page == 0)
        self._add_button("Next ▶", self.page + 1, disabled=self.page == len(SECTIONS))

    def _add_button(self, label: str, target: int, *, disabled: bool):
        button = discord.ui.Button(
            label=label,
            style=discord.ButtonStyle.secondary,
            disabled=disabled,
            row=1,
        )

        async def callback(interaction: discord.Interaction):
            await self.show(interaction, target)

        button.callback = callback
        self.add_item(button)

    async def show(self, interaction: discord.Interaction, page: int):
        self.page = page
        self._rebuild()
        await interaction.response.edit_message(embed=self.current_embed(), view=self)

    def current_embed(self) -> discord.Embed:
        return _build_embed(self.page, self.prefix)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id == self.author_id:
            return True
        await interaction.response.send_message(
            f"Run `{self.prefix}help` to get your own menu.", ephemeral=True
        )
        return False

    async def on_timeout(self):
        for item in self.children:
            item.disabled = True
        if self.message:
            try:
                await self.message.edit(view=self)
            except discord.HTTPException:
                pass


# ─────────────────────────────────────────────────────────────────────────────
# Cog
# ─────────────────────────────────────────────────────────────────────────────

class HelpCog(commands.Cog):

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @commands.command(name="help")
    async def help_cmd(self, ctx: commands.Context, *, topic: str = None):
        """Show all bot commands, or jump to a section or command."""
        prefix = ctx.clean_prefix
        page = 0

        if topic:
            # accept "loans", "loan give", "!loan", "/welcome status"
            key = topic.strip().lower().removeprefix(prefix.lower()).lstrip("/!")
            page = _LOOKUP.get(key) or _LOOKUP.get((key.split() or [""])[0])
            if page is None:
                sections = ", ".join(f"`{s['key']}`" for s in SECTIONS)
                await ctx.reply(
                    f"❌ Nothing found for that. Sections: {sections}",
                    mention_author=False,
                    allowed_mentions=discord.AllowedMentions.none(),
                )
                return

        view = HelpView(ctx.author.id, prefix, page)
        view.message = await ctx.reply(
            embed=view.current_embed(), view=view, mention_author=False
        )


async def setup(bot: commands.Bot):
    await bot.add_cog(HelpCog(bot))
