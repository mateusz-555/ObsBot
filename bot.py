import random
import os
import io
import re
import time
import asyncio
import datetime
from threading import Thread
from flask import Flask
import discord
from discord import app_commands
from discord.ext import commands, tasks

# ================= KONFIGURACJA KANAŁÓW I RÓL =================
TOKEN = os.environ.get("TOKEN")
VERIFY_ROLE_ID = 1579781423030861894            # Zweryfikowany
WELCOME_CHANNEL_ID = 1579515820957106188         # #👋・powitania
DROP_CHANNEL_ID = 1579839099223670834            # #🎉・dropy
COMMANDS_CHANNEL_ID = 1580294198870151219        # #⚙️・komendy
GIVEAWAY_CHANNEL_ID = 1579839224461398046        # #🎁・konkursy
INVITES_CHANNEL_ID = 1579839191859077170         # #📨・sprawdz-zaproszenia
SCAMERS_CHANNEL_ID = 1580286363045994606         # #🚫・scamerzy
HOWTOBUY_CHANNEL_ID = 1580293524136534166        # #🛒・jak-kupic
PROMO_CHANNEL_ID = 1580286395766022214           # #💛・przeceny
AUTOROLE_CHANNEL_ID = 1579623771415781516        # #🔔・auto-role
SHOP_CHANNEL_ID = 1579615781212389396            # #💰・cennik
MARKET_CHANNEL_ID = 1585071772125106260          # #🛒・sprzedam-kupie
PROMO_LOG_CHANNEL_ID = 1585099175123747017       # #📣・promo
AD_CHANNEL_ID = 1585099909432873070              # #📢・reklama
PLUS_MINUS_CHANNEL_ID = 1585103408980037813      # #📊・plusy-i-minusy
TICKET_CATEGORY_ID = 1580691801491112069         # Kategoria na tickety
PROPOSALS_CHANNEL_ID = 1585296229233860648       # #💡・propozycje

# KANAŁY RYNKU I MIDDLEMANA:
CREATE_OFFER_CHANNEL_ID = 1585103204440477848    # #stwórz-ogłoszenie
MARKET_OFFERS_CHANNEL_ID = 1585103258613972992   # #oferty-rynek
FILTER_OFFERS_CHANNEL_ID = 1585103344245014589   # #filtruj-oferty
OFFER_NOTIFY_CHANNEL_ID = 1585103531877073079    # #powiadomienia-oferty

LEGIT_CHANNEL_ID = 1579802316964503552
SALES_LOG_CHANNEL_ID = 1585088394239934565
URLOPY_CHANNEL_ID = 1586110752719241216
AWANSE_CHANNEL_ID = 1586110784281518171

SELLER_ROLE_ID = 1579573517521911860             # Sprzedawca
OWNER_DEPUTY_IDS = [
    1579516869482774528,  # Właściciel
    1579567875310751954,  # Zastępca
]
ADMIN_ROLE_IDS = [
    1579516869482774528,  # Właściciel
    1579567875310751954,  # Zastępca
    1579613251413479516,  # Administrator
]
STAFF_ROLE_IDS = [
    1579516869482774528,  # Właściciel
    1579567875310751954,  # Zastępca
    1579613251413479516,  # Administrator
    1579573517521911860,  # Sprzedawca
]
# ==============================================================

def is_owner_or_deputy():
    async def predicate(interaction: discord.Interaction) -> bool:
        user_roles = [r.id for r in interaction.user.roles]
        if any(r_id in user_roles for r_id in OWNER_DEPUTY_IDS):
            return True
        await interaction.response.send_message("❌ Tej komendy może używać tylko **Właściciel** lub **Zastępca**!", ephemeral=True)
        return False
    return app_commands.check(predicate)

def is_admin_staff():
    async def predicate(interaction: discord.Interaction) -> bool:
        user_roles = [r.id for r in interaction.user.roles]
        if any(r_id in user_roles for r_id in ADMIN_ROLE_IDS):
            return True
        await interaction.response.send_message("❌ Tej komendy może używać tylko **Właściciel**, **Zastępca** lub **Administrator**!", ephemeral=True)
        return False
    return app_commands.check(predicate)

def is_any_staff():
    async def predicate(interaction: discord.Interaction) -> bool:
        user_roles = [r.id for r in interaction.user.roles]
        if any(r_id in user_roles for r_id in STAFF_ROLE_IDS):
            return True
        await interaction.response.send_message("❌ Tej komendy może używać tylko administracja i sprzedawcy **ObsShop**!", ephemeral=True)
        return False
    return app_commands.check(predicate)

intents = discord.Intents.default()
intents.message_content = True
intents.members = True

invite_cache = {}
user_invite_stats = {}
member_inviter = {}
daily_promos = {}
seller_minuses = {}
last_settled_date = ""

active_market_offers = {}
offer_counter = 100

def parse_price_value(price_text: str) -> int:
    clean = price_text.lower().replace(" ", "").replace(",", ".")
    match = re.search(r"(\d+(?:\.\d+)?)\s*(m|mln|k|tys)?", clean)
    if not match:
        return 0
    num = float(match.group(1))
    unit = match.group(2)
    if unit in ["m", "mln"]:
        num *= 1_000_000
    elif unit in ["k", "tys"]:
        num *= 1_000
    return int(num)

def get_stats(user_id: int):
    if user_id not in user_invite_stats:
        user_invite_stats[user_id] = {"joins": 0, "leaves": 0, "fake": 0, "bonus": 0}
    return user_invite_stats[user_id]

async def get_or_create_role(guild: discord.Guild, role_name: str, exact: bool = False) -> discord.Role:
    for r in guild.roles:
        if exact and r.name.lower() == role_name.lower():
            return r
        if not exact and role_name.lower() in r.name.lower():
            return r
    name_to_make = role_name if exact else f"Powiadomienia: {role_name}"
    return await guild.create_role(name=name_to_make, mentionable=True, reason="Auto-rola ObsShop")
ticket_counter = 0

class RenameTicketModal(discord.ui.Modal, title="Zmień nazwę ticketu"):
    nowa_nazwa = discord.ui.TextInput(label="Nowa nazwa kanału", placeholder="np. zakup-farma-steve", max_length=50)

    async def on_submit(self, interaction: discord.Interaction):
        clean_name = self.nowa_nazwa.value.lower().strip().replace(" ", "-")
        await interaction.channel.edit(name=clean_name, reason=f"Zmiana nazwy przez {interaction.user}")
        await interaction.response.send_message(f"✅ Zmieniono nazwę ticketu na **`#{clean_name}`**!", ephemeral=True)
        
OPINIE_CHANNEL_ID = 1586156237555503155
OPINIE_COUNTER_CHANNEL_ID = 1586160197213360170

async def update_opinie_counter(guild: discord.Guild):
    if not guild or not OPINIE_COUNTER_CHANNEL_ID:
        return
    counter_ch = guild.get_channel(OPINIE_COUNTER_CHANNEL_ID)
    opinie_ch = guild.get_channel(OPINIE_CHANNEL_ID)
    if not counter_ch or not opinie_ch:
        return
    count = 0
    async for msg in opinie_ch.history(limit=500):
        if msg.author.id == bot.user.id and msg.embeds:
            count += 1
    try:
        await counter_ch.edit(name=f"⭐・Opinie: {count}")
    except Exception:
        pass

class OpiniaModal(discord.ui.Modal, title="⭐ Wystaw opinię • ObsShop"):
    def __init__(self, sprzedawca_name: str = "ObsShop"):
        super().__init__()
        self.sprzedawca_name = sprzedawca_name

    ocena = discord.ui.TextInput(
        label="Ocena w skali od 1 do 5",
        placeholder="Wpisz liczbę: 5",
        min_length=1,
        max_length=1,
        default="5",
        required=True
    )
    sprzedawca = discord.ui.TextInput(
        label="Kto Cię obsługiwał? (nick sprzedawcy)",
        placeholder="Np. Mateusz / ObsShop",
        max_length=50,
        required=True
    )
    tresc = discord.ui.TextInput(
        label="Twoja opinia o zakupach",
        style=discord.TextStyle.paragraph,
        placeholder="Napisz jak przebiegła transakcja, szybkość realizacji itp.",
        min_length=5,
        max_length=400,
        required=True
    )

    async def on_submit(self, interaction: discord.Interaction):
        try:
            stars_num = int(self.ocena.value.strip())
            if stars_num < 1 or stars_num > 5:
                raise ValueError
        except ValueError:
            return await interaction.response.send_message("❌ Podaj poprawną ocenę od **1** do **5**!", ephemeral=True)

        stars_str = "⭐" * stars_num + "☆" * (5 - stars_num)
        guild = bot.get_guild(interaction.guild_id) if interaction.guild_id else (bot.guilds[0] if bot.guilds else None)
        opinie_ch = guild.get_channel(OPINIE_CHANNEL_ID) if guild else None

        if not opinie_ch:
            return await interaction.response.send_message("❌ Nie skonfigurowano kanału opinii na serwerze.", ephemeral=True)

        embed = discord.Embed(
            title=f"{stars_str} ({stars_num}/5) • Nowa Opinia!",
            description=f"> *{self.tresc.value.strip()}*",
            color=discord.Color.gold()
        )
        embed.add_field(name="🛒 Kupujący", value=interaction.user.mention, inline=True)
        embed.add_field(name="👮 Sprzedawca", value=self.sprzedawca.value.strip(), inline=True)
        embed.set_thumbnail(url=interaction.user.display_avatar.url)
        embed.set_footer(text="ObsShop • Zweryfikowana opinia po zakupie")

        await opinie_ch.send(embed=embed)
        await update_opinie_counter(guild)
        await interaction.response.send_message(f"✅ Dziękujemy! Twoja opinia została opublikowana na kanale {opinie_ch.mention}!", ephemeral=True)

class OpiniaPVView(discord.ui.View):
    def __init__(self, sprzedawca_name: str = "ObsShop"):
        super().__init__(timeout=None)
        self.sprzedawca_name = sprzedawca_name

    @discord.ui.button(label="Wystaw opinię o sklepie", style=discord.ButtonStyle.success, emoji="⭐", custom_id="open_opinia_modal_btn")
    async def open_opinia(self, interaction: discord.Interaction, button: discord.ui.Button):
        modal = OpiniaModal(sprzedawca_name=self.sprzedawca_name)
        modal.sprzedawca.default = self.sprzedawca_name
        await interaction.response.send_modal(modal)
        
SPRZEDAWCA_ROLE_ID = 1579573517521911860
WLASCICIEL_ROLE_ID = 1579516869482774528
OSOBY_COUNTER_CHANNEL_ID = 1586180912884744213
LEGITY_COUNTER_CHANNEL_ID = 1586181139163385856
RANKING_SPRZEDAWCOW_CHANNEL_ID = 1586181954724696094
KONKURS_SPRZ_FILE = "konkurs_sprzedawcow.json"
KONKURS_SPRZ_STATE = {"active": False, "end_ts": 0, "prize": "", "message_id": None, "scores": {}}

def load_konkurs_sprz() -> dict:
    if not KONKURS_SPRZ_STATE.get("active") and os.path.exists(KONKURS_SPRZ_FILE):
        try:
            with open(KONKURS_SPRZ_FILE, "r", encoding="utf-8") as f:
                KONKURS_SPRZ_STATE.update(json.load(f))
        except Exception:
            pass
    return KONKURS_SPRZ_STATE

def save_konkurs_sprz(data: dict):
    KONKURS_SPRZ_STATE.clear()
    KONKURS_SPRZ_STATE.update(data)
    try:
        with open(KONKURS_SPRZ_FILE, "w", encoding="utf-8") as f:
            json.dump(KONKURS_SPRZ_STATE, f, ensure_ascii=False, indent=2)
    except Exception:
        pass

def add_sprzedawca_point(member: discord.Member, tickets_delta: int = 0, legits_delta: int = 0) -> bool:
    if not member or member.bot:
        return False
    if SPRZEDAWCA_ROLE_ID not in [r.id for r in member.roles]:
        return False
    data = load_konkurs_sprz()
    if not data.get("active"):
        return False
    uid = str(member.id)
    entry = data["scores"].get(uid, {"tickets": 0, "legits": 0})
    entry["tickets"] = max(0, entry.get("tickets", 0) + tickets_delta)
    entry["legits"] = max(0, entry.get("legits", 0) + legits_delta)
    data["scores"][uid] = entry
    save_konkurs_sprz(data)
    return True

class ClosedTicketManageView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Przywróć ticket", style=discord.ButtonStyle.success, emoji="🔓", custom_id="reopen_ticket_btn")
    async def reopen_ticket(self, interaction: discord.Interaction, button: discord.ui.Button):
        user_roles = [r.id for r in interaction.user.roles]
        if not any(r_id in user_roles for r_id in STAFF_ROLE_IDS) and not interaction.user.guild_permissions.administrator:
            return await interaction.response.send_message("❌ Tylko ekipa **ObsShop** może przywrócić ticket!", ephemeral=True)

        for target in interaction.channel.overwrites:
            if isinstance(target, discord.Member) and not target.bot:
                await interaction.channel.set_permissions(target, view_channel=True, send_messages=True, read_message_history=True)

        new_name = interaction.channel.name.replace("zamkniety-", "", 1)
        try:
            await interaction.channel.edit(name=new_name)
        except Exception:
            pass
        await interaction.response.send_message(f"🔓 Ticket został przywrócony przez {interaction.user.mention}! Klient odzyskał dostęp do kanału.")

    @discord.ui.button(label="Usuń na stałe", style=discord.ButtonStyle.danger, emoji="🗑️", custom_id="delete_ticket_perm_btn")
    async def delete_ticket_perm(self, interaction: discord.Interaction, button: discord.ui.Button):
        user_roles = [r.id for r in interaction.user.roles]
        if not any(r_id in user_roles for r_id in STAFF_ROLE_IDS) and not interaction.user.guild_permissions.administrator:
            return await interaction.response.send_message("❌ Tylko ekipa **ObsShop** może usunąć ticket!", ephemeral=True)
        await interaction.response.send_message("🗑️ Usuwam kanał ticketu...", ephemeral=True)
        await interaction.channel.delete(reason=f"Ticket usunięty na stałe przez {interaction.user}")
class CloseTicketView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Odbierz ticket", style=discord.ButtonStyle.success, emoji="🙋", custom_id="claim_ticket_btn")
    async def claim_ticket(self, interaction: discord.Interaction, button: discord.ui.Button):
        user_roles = [r.id for r in interaction.user.roles]
        if not any(r_id in user_roles for r_id in STAFF_ROLE_IDS) and not interaction.user.guild_permissions.administrator:
            return await interaction.response.send_message("❌ Tylko ekipa **ObsShop** może odbierać tickety!", ephemeral=True)

        if interaction.channel.topic and interaction.channel.topic.startswith("CLAIMED:"):
            claimer_id = interaction.channel.topic.split(":")[1]
            return await interaction.response.send_message(f"⚠️ Ten ticket został już odebrany przez <@{claimer_id}>!", ephemeral=True)

        for target in list(interaction.channel.overwrites.keys()):
            if isinstance(target, discord.Role) and target.id in STAFF_ROLE_IDS:
                if target.id != WLASCICIEL_ROLE_ID and target.id not in OWNER_DEPUTY_IDS:
                    await interaction.channel.set_permissions(target, view_channel=False)

        await interaction.channel.set_permissions(interaction.user, view_channel=True, send_messages=True, read_message_history=True)
        await interaction.channel.edit(topic=f"CLAIMED:{interaction.user.id}")

        if add_sprzedawca_point(interaction.user, tickets_delta=1):
            await refresh_konkurs_sprz_board(interaction.guild)

        await interaction.response.send_message(f"✅ Ticket został odebrany przez {interaction.user.mention}! Pozostali sprzedawcy nie widzą już tego kanału.")

    @discord.ui.button(label="Zwolnij ticket", style=discord.ButtonStyle.secondary, emoji="🔓", custom_id="unclaim_ticket_btn")
    async def unclaim_ticket(self, interaction: discord.Interaction, button: discord.ui.Button):
        user_roles = [r.id for r in interaction.user.roles]
        is_boss = (WLASCICIEL_ROLE_ID in user_roles) or any(r_id in user_roles for r_id in OWNER_DEPUTY_IDS) or (interaction.user.id == interaction.guild.owner_id)
        if not is_boss:
            return await interaction.response.send_message("❌ Tylko **Właściciel** i **Zastępca właściciela** mogą zwolnić odebrany ticket!", ephemeral=True)

        if not interaction.channel.topic or not interaction.channel.topic.startswith("CLAIMED:"):
            return await interaction.response.send_message("⚠️ Ten ticket nie jest obecnie przez nikogo odebrany.", ephemeral=True)

        old_claimer_id = int(interaction.channel.topic.split(":")[1])
        old_member = interaction.guild.get_member(old_claimer_id)
        if old_member:
            await interaction.channel.set_permissions(old_member, overwrite=None)
            if add_sprzedawca_point(old_member, tickets_delta=-1):
                await refresh_konkurs_sprz_board(interaction.guild)

        for r_id in STAFF_ROLE_IDS:
            role_obj = interaction.guild.get_role(r_id)
            if role_obj:
                await interaction.channel.set_permissions(role_obj, view_channel=True, send_messages=True, read_message_history=True)

        await interaction.channel.edit(topic=None)
        await interaction.response.send_message(f"🔓 Ticket został zwolniony przez {interaction.user.mention} i ponownie widzą go wszyscy sprzedawcy!")

    @discord.ui.button(label="Zmień nazwę", style=discord.ButtonStyle.secondary, emoji="✏️", custom_id="rename_ticket_btn")
    async def rename_ticket(self, interaction: discord.Interaction, button: discord.ui.Button):
        user_roles = [r.id for r in interaction.user.roles]
        if not any(r_id in user_roles for r_id in STAFF_ROLE_IDS) and not interaction.user.guild_permissions.administrator:
            return await interaction.response.send_message("❌ Tylko ekipa **ObsShop** może zmieniać nazwę ticketu!", ephemeral=True)
        await interaction.response.send_modal(RenameTicketModal())

    @discord.ui.button(label="Zamknij ticket", style=discord.ButtonStyle.danger, emoji="🔒", custom_id="close_ticket_btn")
    async def close_ticket(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True)

        lines = [f"=== ZAPIS TICKETU: #{interaction.channel.name} ==="]
        async for msg in interaction.channel.history(limit=200, oldest_first=True):
            time_str = msg.created_at.strftime("%Y-%m-%d %H:%M")
            content = msg.content or ("[Załącznik / Embed]" if (msg.attachments or msg.embeds) else "")
            lines.append(f"[{time_str}] {msg.author}: {content}")

        transcript_text = "\n".join(lines)
        embed_info = discord.Embed(
            title="📁 Zapis rozmowy z ticketu • ObsShop",
            description=f"Twój ticket **#{interaction.channel.name}** został zamknięty.\nPełny zapis rozmowy znajdziesz w załączniku poniżej.",
            color=discord.Color.blurple()
        )

        for target in list(interaction.channel.overwrites.keys()):
            if isinstance(target, discord.Member) and not target.bot:
                target_roles = [r.id for r in target.roles]
                if not any(r_id in target_roles for r_id in STAFF_ROLE_IDS):
                    await interaction.channel.set_permissions(target, view_channel=False)
                try:
                    file_obj = discord.File(io.BytesIO(transcript_text.encode("utf-8")), filename=f"{interaction.channel.name}.txt")
                    await target.send(embed=embed_info, file=file_obj)
                    opinia_emb = discord.Embed(
                        title="⭐ Dziękujemy za skorzystanie z ObsShop!",
                        description=f"Cześć {target.mention}!\n\nTwój ticket został zamknięty przez **{interaction.user.display_name}**.\nKliknij przycisk poniżej i zostaw opinię na <#{OPINIE_CHANNEL_ID}>!",
                        color=discord.Color.gold()
                    )
                    opinia_emb.set_footer(text="ObsShop • Twoja opinia jest dla nas ważna")
                    await target.send(embed=opinia_emb, view=OpiniaPVView(sprzedawca_name=interaction.user.display_name))
                except Exception:
                    pass

        closed_emb = discord.Embed(
            title="🔒 Ticket zamknięty",
            description=f"Ticket został natychmiast zamknięty przez {interaction.user.mention} i ukryty przed klientem.\nJeśli kliknąłeś przez przypadek, kliknij **🔓 Przywróć ticket**.",
            color=discord.Color.orange()
        )
        await interaction.channel.send(embed=closed_emb, view=ClosedTicketManageView())
        await interaction.followup.send("✅ Ticket zamknięty natychmiastowo!", ephemeral=True)

async def auto_close_ticket_after_15s(channel: discord.TextChannel, winner: discord.Member):
    await asyncio.sleep(15)
    lines = [f"=== ZAPIS TICKETU: #{channel.name} ==="]
    try:

        async for msg in channel.history(limit=200, oldest_first=True):
            time_str = msg.created_at.strftime("%Y-%m-%d %H:%M")
            content = msg.content or ("[Załącznik / Embed]" if (msg.attachments or msg.embeds) else "")
            lines.append(f"[{time_str}] {msg.author}: {content}")

        transcript_text = "\n".join(lines)
        embed_info = discord.Embed(
            title="📁 Zapis rozmowy z ticketu • ObsShop",
            description=f"Twój ticket **#{channel.name}** został automatycznie zamknięty po odebraniu nagrody.",
            color=discord.Color.blurple()
        )
        try:
            file_obj = discord.File(io.BytesIO(transcript_text.encode("utf-8")), filename=f"{channel.name}.txt")
            await winner.send(embed=embed_info, file=file_obj)
        except discord.Forbidden:
            pass

        opinia_emb = discord.Embed(
            title="⭐ Dziękujemy za odebranie nagrody w ObsShop!",
            description=(
                f"Cześć {winner.mention}!\n\n"
                f"Twoja nagroda została pomyślnie nadana, a ticket zamknięty.\n"
                f"Będziemy wdzięczni, jeśli klikniesz przycisk poniżej i zostawisz opinię na <#{OPINIE_CHANNEL_ID}>!"
            ),
            color=discord.Color.gold()
        )
        opinia_emb.set_footer(text="ObsShop • Twoja opinia jest dla nas ważna")
        try:
            await winner.send(embed=opinia_emb, view=OpiniaPVView(sprzedawca_name="ObsShop"))
        except discord.Forbidden:
            pass
    except Exception:
        pass

    try:
        await channel.delete(reason="Automatyczne zamknięcie ticketu po odebraniu nagrody")
    except discord.NotFound:
        pass
COLOR_PRESETS = {
    "czerwony": "#e74c3c",
    "niebieski": "#3498db",
    "zielony": "#2ecc71",
    "zolty": "#f1c40f",
    "zloty": "#f1c40f",
    "fioletowy": "#9b59b6",
    "rozowy": "#ff66b2",
    "pomaranczowy": "#e67e22",
    "bialy": "#ffffff",
    "czarny": "#111111",
}

def parse_custom_color(raw: str) -> discord.Color:
    clean = raw.strip().lower()
    if clean in COLOR_PRESETS:
        clean = COLOR_PRESETS[clean]
    clean = clean.lstrip("#")
    return discord.Color(int(clean, 16))

class ClaimColorModal(discord.ui.Modal, title="Odbierz własny kolor nicku"):
    kolor_txt = discord.ui.TextInput(
        label="Wpisz kolor (np. czerwony, fioletowy lub #ff0055)",
        placeholder="np. rozowy lub #ff0055",
        max_length=25
    )

    async def on_submit(self, interaction: discord.Interaction):
        try:
            color = parse_custom_color(self.kolor_txt.value)
        except ValueError:
            return await interaction.response.send_message("❌ Niepoprawny kolor! Wpisz np. `czerwony`, `fioletowy` lub kod HEX `#ff0055`.", ephemeral=True)

        guild = interaction.guild
        member = interaction.user
        role_name = f"Kolor • {member.name}"
        existing = discord.utils.get(guild.roles, name=role_name)
        try:
            if existing:
                await existing.edit(color=color, reason="Odbiór nagrody z /drop")
                role = existing
            else:
                role = await guild.create_role(name=role_name, color=color, reason="Odbiór nagrody z /drop")
                if guild.me.top_role.position > 1:
                    await role.edit(position=guild.me.top_role.position - 1)
            if role not in member.roles:
                await member.add_roles(role)
            last_drop_wins.pop(member.id, None)
            await interaction.response.send_message(
                f"✅ {member.mention}, dostałeś swój **własny kolor nicku** (**{self.kolor_txt.value}**)! 🔒 Ticket zamknie się automatycznie za **15 sekund**, a zapis rozmowy wyślę Ci na PV."
            )
            asyncio.create_task(auto_close_ticket_after_15s(interaction.channel, member))
        except discord.Forbidden:
            await interaction.response.send_message("❌ Przesuń rolę bota `Admin ObsShop` wyżej na liście ról!", ephemeral=True)
class ClaimCustomRoleModal(discord.ui.Modal, title="Stwórz swoją własną rangę"):
    nazwa_roli = discord.ui.TextInput(
        label="Jaka ma być nazwa Twojej własnej rangi?",
        placeholder="np. Król Anarchii",
        max_length=40
    )
    kolor_roli = discord.ui.TextInput(
        label="Kolor rangi (np. zloty, fioletowy lub #00ffcc)",
        placeholder="np. zloty lub #00ffcc",
        default="zloty",
        max_length=25
    )

    async def on_submit(self, interaction: discord.Interaction):
        try:
            color = parse_custom_color(self.kolor_roli.value)
        except ValueError:
            return await interaction.response.send_message("❌ Niepoprawny kolor! Wpisz np. `zloty` lub kod HEX `#00ffcc`.", ephemeral=True)

        guild = interaction.guild
        member = interaction.user
        try:
            role = await guild.create_role(name=self.nazwa_roli.value.strip(), color=color, hoist=True, reason="Wygrana własna ranga z /drop")
            if guild.me.top_role.position > 1:
                await role.edit(position=guild.me.top_role.position - 1)
            await member.add_roles(role)
            last_drop_wins.pop(member.id, None)
            await interaction.response.send_message(
                f"🎉 {member.mention}, dostałeś swoją **własną rangę** {role.mention}! 🔒 Ticket zamknie się automatycznie za **15 sekund**, a zapis rozmowy wyślę Ci na PV."
            )
            asyncio.create_task(auto_close_ticket_after_15s(interaction.channel, member))
        except discord.Forbidden:
            await interaction.response.send_message("❌ Przesuń rolę bota `Admin ObsShop` wyżej na liście ról!", ephemeral=True)
class TicketCustomRoleStartView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Wpisz swoją rangę, którą chcesz", style=discord.ButtonStyle.success, emoji="🏷️", custom_id="ticket_start_custom_role_btn")
    async def open_role_form(self, interaction: discord.Interaction, button: discord.ui.Button):
        has_ss = False
        async for msg in interaction.channel.history(limit=30):
            if msg.author.id == interaction.user.id and len(msg.attachments) > 0:
                has_ss = True
                break
        if not has_ss:
            return await interaction.response.send_message(
                f"❌ **Najpierw wyślij na tym czacie screena (SS)** swojej wygranej z kanału <#{DROP_CHANNEL_ID}>!",
                ephemeral=True
            )

        prize = None
        found_msg_id = None
        drop_ch = interaction.guild.get_channel(DROP_CHANNEL_ID)
        if drop_ch:
            async for hist_msg in drop_ch.history(limit=80):
                if hist_msg.author.id != bot.user.id or not hist_msg.embeds or hist_msg.id in claimed_drop_msg_ids:
                    continue
                emb = hist_msg.embeds[0]
                if emb.title == "✅ Wygrana" and interaction.user.mention in (emb.description or ""):
                    for line in (emb.description or "").splitlines():
                        if "Nagroda:" in line:
                            prize = line.split("Nagroda:")[1].replace("*", "").strip()
                            found_msg_id = hist_msg.id
                            break
                if prize:
                    break

        if not prize or "własna ranga" not in prize.lower():
            return await interaction.response.send_message(
                f"❌ **Coś jest nie tak!** Nie masz nieodebranej wygranej **🏷️ Własna ranga** na kanale <#{DROP_CHANNEL_ID}>!",
                ephemeral=True
            )

        claimed_drop_msg_ids.add(found_msg_id)
        await interaction.response.send_modal(ClaimCustomRoleModal())

class TicketColorStartView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Wpisz kolor, który chcesz", style=discord.ButtonStyle.primary, emoji="🎨", custom_id="ticket_start_color_btn")
    async def open_color_form(self, interaction: discord.Interaction, button: discord.ui.Button):
        has_ss = False
        async for msg in interaction.channel.history(limit=30):
            if msg.author.id == interaction.user.id and len(msg.attachments) > 0:
                has_ss = True
                break
        if not has_ss:
            return await interaction.response.send_message(
                f"❌ **Najpierw wyślij na tym czacie screena (SS)** swojej wygranej z kanału <#{DROP_CHANNEL_ID}>!",
                ephemeral=True
            )

        prize = None
        found_msg_id = None
        drop_ch = interaction.guild.get_channel(DROP_CHANNEL_ID)
        if drop_ch:
            async for hist_msg in drop_ch.history(limit=80):
                if hist_msg.author.id != bot.user.id or not hist_msg.embeds or hist_msg.id in claimed_drop_msg_ids:
                    continue
                emb = hist_msg.embeds[0]
                if emb.title == "✅ Wygrana" and interaction.user.mention in (emb.description or ""):
                    for line in (emb.description or "").splitlines():
                        if "Nagroda:" in line:
                            prize = line.split("Nagroda:")[1].replace("*", "").strip()
                            found_msg_id = hist_msg.id
                            break
                if prize:
                    break

        if not prize or "kolor nicku" not in prize.lower():
            return await interaction.response.send_message(
                f"❌ **Coś jest nie tak!** Nie masz nieodebranej wygranej **🎨 Własny kolor nicku** na kanale <#{DROP_CHANNEL_ID}>!",
                ephemeral=True
            )

        claimed_drop_msg_ids.add(found_msg_id)
        await interaction.response.send_modal(ClaimColorModal())


class TicketSelect(discord.ui.Select):
    def __init__(self):
        options = [
            discord.SelectOption(label="Zakup", value="zakup", emoji="🛒", description="Kupno itemów / usług za kasę LF"),
            discord.SelectOption(label="Sprzedaż", value="sprzedaz", emoji="💰", description="Sprzedaż itemów / kasy LF dla ObsShop"),
            discord.SelectOption(label="Unikalna ranga", value="unikalna_ranga", emoji="👑", description="Odbiór unikalnej rangi (Szczęściarz, VIP, Elita, Legenda)"),
            discord.SelectOption(label="Własna rola", value="wlasna_rola", emoji="🏷️", description="Odbiór i stworzenie własnej rangi z /drop"),
            discord.SelectOption(label="Kolor nicku", value="kolor_nicku", emoji="🎨", description="Odbiór własnego koloru nicku z /drop"),
            discord.SelectOption(label="Pomoc", value="pomoc", emoji="🛠️", description="Pomoc z wymianą lub pytanie do administracji"),
            discord.SelectOption(label="Inne", value="inne", emoji="📩", description="Współpraca lub inna sprawa"),
            discord.SelectOption(label="Konkursy", value="konkursy", description="Odbiór nagrody z konkursu", emoji="🎁"),
        ]
        super().__init__(placeholder="Wybierz temat ticketu", min_values=1, max_values=1, options=options, custom_id="obsshop_ticket_select")

    async def callback(self, interaction: discord.Interaction):
        global ticket_counter
        choice = self.values[0]
        guild = interaction.guild

        for ch in guild.text_channels:
            if ch.category_id == TICKET_CATEGORY_ID and interaction.user in ch.overwrites:
                return await interaction.response.send_message(f"❌ Masz już otwarty ticket: {ch.mention}", ephemeral=True)

        ticket_counter += 1
        channel_name = f"ticket-{ticket_counter:04d}"

        overwrites = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            interaction.user: discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True),
            guild.me: discord.PermissionOverwrite(view_channel=True, send_messages=True, manage_channels=True)
        }
        staff_mentions = []
        for role_id in STAFF_ROLE_IDS:
            role = guild.get_role(role_id)
            if role:
                overwrites[role] = discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True)
                staff_mentions.append(role.mention)

        notes = {
            "zakup": (f"🛒 Ticket #{ticket_counter:04d}: ZAKUP (Anarchia LF)", f"Witaj {interaction.user.mention}!\n\n**Notatka przed zakupem:**\n• Napisz, **co dokładnie chcesz kupić**.\n• Podaj **ile kasy LF** oferujesz.\n• Podaj swój **nick z serwera Anarchia**.\n• Poczekaj na odpowiedź sprzedawcy **ObsShop**."),
            "sprzedaz": (f"💰 Ticket #{ticket_counter:04d}: SPRZEDAŻ (Anarchia LF)", f"Witaj {interaction.user.mention}!\n\n**Notatka dla sprzedającego:**\n• Napisz, **co chcesz sprzedać** i podaj cenę w **kasie LF**.\n• Wyślij screeny itemów.\n• Podaj swój **nick z serwera Anarchia**."),
            "unikalna_ranga": (f"👑 Ticket #{ticket_counter:04d}: UNIKALNA RANGA", f"Witaj {interaction.user.mention}!\n\n• Wyślij tutaj **screena (SS)** swojej wygranej z kanału <#{DROP_CHANNEL_ID}>.\n• Bot automatycznie sprawdzi wygraną i nada Ci Twoją unikalną rangę (`🍀 Szczęściarz`, `⭐ VIP`, `💎 Elita` lub `👑 Legenda Ana Shop`)!"),
            "wlasna_rola": (f"🏷️ Ticket #{ticket_counter:04d}: WŁASNA ROLA", f"Witaj {interaction.user.mention}!\n\n• Wyślij tutaj **screena (SS)** swojej wygranej z kanału <#{DROP_CHANNEL_ID}>.\n• Bot wyświetli formularz, w którym wpiszesz nazwę i kolor swojej wymarzonej rangi!"),
            "kolor_nicku": (f"🎨 Ticket #{ticket_counter:04d}: KOLOR NICKU", f"Witaj {interaction.user.mention}!\n\n• Wyślij tutaj **screena (SS)** swojej wygranej z kanału <#{DROP_CHANNEL_ID}>.\n• Bot wyświetli formularz wyboru koloru Twojego nicku!"),
            "pomoc": (f"🛠️ Ticket #{ticket_counter:04d}: POMOC", f"Witaj {interaction.user.mention}!\n\n**Notatka wsparcia:**\n• Opisz dokładnie swój problem lub pytanie.\n• Podaj swój **nick z gry**."),
            "inne": (f"📩 Ticket #{ticket_counter:04d}: INNE", f"Witaj {interaction.user.mention}!\n\n**Notatka:**\n• Opisz szczegółowo swoją sprawę lub propozycję współpracy."),
            "konkursy": (f"🎁 Ticket #{ticket_counter:04d} • Konkursy", "Napisz, jaki konkurs wygrałeś i jaką nagrodę masz do odebrania!"),
        }
        title, desc = notes[choice]
        ticket_category = guild.get_channel(TICKET_CATEGORY_ID) or interaction.channel.category
        channel = await guild.create_text_channel(name=channel_name, category=ticket_category, overwrites=overwrites)
        embed = discord.Embed(title=title, description=desc, color=discord.Color.green())
        embed.set_footer(text="ObsShop • System Ticketów Anarchia")
        if choice == "wlasna_rola":
            ticket_view = TicketCustomRoleStartView()
            for item in CloseTicketView().children:
                ticket_view.add_item(item)
        elif choice == "kolor_nicku":
            ticket_view = TicketColorStartView()
            for item in CloseTicketView().children:
                ticket_view.add_item(item)
        else:
            ticket_view = CloseTicketView()

        await channel.send(content=f"{interaction.user.mention} " + " ".join(staff_mentions), embed=embed, view=ticket_view)
        await interaction.response.send_message(f"✅ Otworzono ticket: {channel.mention}", ephemeral=True)                

class TicketSelectView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
        self.add_item(TicketSelect())

class OfferNotifyButtonView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Powiadomienia o ofertach", style=discord.ButtonStyle.primary, emoji="🔔", custom_id="obsshop_offer_notify_btn")
    async def toggle_offer_notify(self, interaction: discord.Interaction, button: discord.ui.Button):
        role = await get_or_create_role(interaction.guild, "Powiadomienia o ofertach", exact=True)
        try:
            if role in interaction.user.roles:
                await interaction.user.remove_roles(role, reason="Wyłączenie powiadomień o ofertach")
                await interaction.response.send_message("🔕 Wyłączono powiadomienia o nowych ofertach na rynku.", ephemeral=True)
            else:
                await interaction.user.add_roles(role, reason="Włączenie powiadomień o ofertach")
                await interaction.response.send_message("🔔 Włączono powiadomienia o nowych ofertach na rynku!", ephemeral=True)
        except discord.Forbidden:
            await interaction.response.send_message("❌ Przesuń rolę bota wyżej na liście ról!", ephemeral=True)

class CreateOfferModal(discord.ui.Modal, title="Stwórz ogłoszenie sprzedaży"):
    mc_nick = discord.ui.TextInput(label="Twój nick z Minecrafta", placeholder="np. Steve123", max_length=32)
    nazwa = discord.ui.TextInput(label="Nazwa przedmiotu / usługi", placeholder="np. Wzmocniona elka / Farma 100x50", max_length=100)
    opis = discord.ui.TextInput(label="Opis przedmiotu", style=discord.TextStyle.paragraph, placeholder="Opisz dokładnie co sprzedajesz...", max_length=1000)
    cena = discord.ui.TextInput(label="Cena w kasie LF (lub: DO NEGOCJACJI)", placeholder="np. 50k LF lub DO NEGOCJACJI", max_length=50)

    async def on_submit(self, interaction: discord.Interaction):
        global offer_counter
        for oid, info in list(active_market_offers.items()):
            if info["author_id"] == interaction.user.id:
                return await interaction.response.send_message(
                    f"❌ Masz już jedno aktywne ogłoszenie (**OFERTA #{oid}**)! Usuń je najpierw komendą `/usun-ogloszenie`.",
                    ephemeral=True
                )

        market_ch = interaction.guild.get_channel(MARKET_OFFERS_CHANNEL_ID)
        if not market_ch:
            return await interaction.response.send_message("❌ Nie znaleziono kanału `#oferty-rynek`!", ephemeral=True)

        offer_counter += 1
        oid = offer_counter
        price_raw = self.cena.value.strip()
        price_num = parse_price_value(price_raw)
        notify_role = await get_or_create_role(interaction.guild, "Powiadomienia o ofertach", exact=True)

        embed = discord.Embed(
            title=f"📦 {self.nazwa.value}",
            description=f"```{self.opis.value}```",
            color=discord.Color.purple(),
            timestamp=discord.utils.utcnow()
        )
        embed.set_author(name="RYNEK • ObsShop", icon_url=interaction.guild.icon.url if interaction.guild.icon else None)
        embed.add_field(name="Wystawione przez", value=interaction.user.mention, inline=True)
        embed.add_field(name="MC:", value=f"`{self.mc_nick.value}`", inline=True)
        embed.add_field(name="\u200b", value="\u200b", inline=True)
        embed.add_field(name="CENA", value=f"**{price_raw.upper()}**", inline=True)
        embed.add_field(name="OFERTA", value=f"**#{oid}**", inline=True)
        embed.set_thumbnail(url=interaction.user.display_avatar.url)
        embed.set_footer(text=f"Oferta sprzedaży #{oid} • ObsShop Rynek")

        msg = await market_ch.send(
            content=f"{notify_role.mention}\n**Oferta #{oid}** • dołącz do wątku pod ogłoszeniem, aby negocjować",
            embed=embed
        )

        thread = await msg.create_thread(name=f"{self.nazwa.value[:80]} (#{oid})", auto_archive_duration=1440)
        await thread.send(
            f"👋 Witaj w wątku negocjacji **Oferty #{oid}** wystawionej przez {interaction.user.mention}!\n"
            f"• Dogadaliście się co do ceny? Wpiszcie **`/ustaw`**, aby wezwać Middlemana z ekipy **ObsShop**.\n"
            f"• Autor ogłoszenia może wyrzucić gracza komendą **`/wyrzuc @gracz`** lub zamknąć ofertę komendą **`/usun-ogloszenie`**."
        )

        active_market_offers[oid] = {
            "author_id": interaction.user.id,
            "mc_nick": self.mc_nick.value,
            "title": self.nazwa.value,
            "desc": self.opis.value,
            "price_str": price_raw.upper(),
            "price_num": price_num,
            "msg_id": msg.id,
            "thread_id": thread.id,
            "created_at": discord.utils.utcnow().timestamp()
        }
        await interaction.response.send_message(f"✅ Wystawiono **Ofertę #{oid}** na {market_ch.mention}! Wątek: {thread.mention}", ephemeral=True)

class CreateOfferPanelView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Stwórz ogłoszenie sprzedaży", style=discord.ButtonStyle.success, emoji="📢", custom_id="obsshop_create_offer_btn")
    async def open_offer_modal(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(CreateOfferModal())

class FilterOffersSelect(discord.ui.Select):
    def __init__(self):
        options = [
            discord.SelectOption(label="Od najdroższych", value="expensive", emoji="📈", description="Najpierw najwyższe ceny"),
            discord.SelectOption(label="Od najtańszych", value="cheap", emoji="📉", description="Najpierw najniższe ceny"),
            discord.SelectOption(label="Od najnowszych", value="newest", emoji="✨", description="Najświeższe ogłoszenia na górze"),
            discord.SelectOption(label="Od najstarszych", value="oldest", emoji="⏳", description="Najdłużej wystawione na górze"),
        ]
        super().__init__(placeholder="Wybierz sposób sortowania ofert...", min_values=1, max_values=1, options=options, custom_id="obsshop_filter_offers_select")

    async def callback(self, interaction: discord.Interaction):
        if not active_market_offers:
            return await interaction.response.send_message("📭 Obecnie nie ma żadnych aktywnych ofert na rynku.", ephemeral=True)

        mode = self.values[0]
        items = list(active_market_offers.items())
        if mode == "expensive":
            items.sort(key=lambda x: x[1]["price_num"], reverse=True)
            header = "📈 Oferty posortowane: Od najdroższych"
        elif mode == "cheap":
            items.sort(key=lambda x: (x[1]["price_num"] == 0, x[1]["price_num"]))
            header = "📉 Oferty posortowane: Od najtańszych"
        elif mode == "newest":
            items.sort(key=lambda x: x[1]["created_at"], reverse=True)
            header = "✨ Oferty posortowane: Od najnowszych"
        else:
            items.sort(key=lambda x: x[1]["created_at"])
            header = "⏳ Oferty posortowane: Od najstarszych"

        lines = [f"**#{oid}** | **{info['title']}** — `{info['price_str']}` | Wątek: <#{info['thread_id']}>" for oid, info in items[:15]]
        embed = discord.Embed(title=header, description="\n".join(lines), color=discord.Color.purple())
        embed.set_footer(text="Kliknij niebieski link wątku przy wybranej ofercie, aby dołączyć do negocjacji!")
        await interaction.response.send_message(embed=embed, ephemeral=True)

class FilterOffersView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
        self.add_item(FilterOffersSelect())

class GiveawayView(discord.ui.View):
    def __init__(self, nagroda: str, wygrani: int, organizator: discord.Member):
        super().__init__(timeout=None)
        self.nagroda = nagroda
        self.wygrani = wygrani
        self.organizator = organizator
        self.participants = set()

    @discord.ui.button(label="Weź udział! (0)", style=discord.ButtonStyle.success, emoji="🎉")
    async def join_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id in self.participants:
            self.participants.remove(interaction.user.id)
            msg = "❌ Wypisałeś się z konkursu."
        else:
            self.participants.add(interaction.user.id)
            msg = "✅ Dołączyłeś do konkursu! Powodzenia!"
        button.label = f"Weź udział! ({len(self.participants)})"
        embed = interaction.message.embeds[0]
        embed.set_field_at(1, name="👥 Uczestnicy:", value=str(len(self.participants)), inline=True)
        await interaction.message.edit(embed=embed, view=self)
        await interaction.response.send_message(msg, ephemeral=True)
        
def get_pure_sellers(guild: discord.Guild) -> list[discord.Member]:
    seller_role = guild.get_role(SELLER_ROLE_ID)
    if not seller_role:
        return []
    pure_sellers = []
    for member in seller_role.members:
        if member.bot:
            continue
        user_role_ids = [r.id for r in member.roles]
        # Pomija Właściciela, Zastępcę i Administratora (nawet jeśli mają rolę Sprzedawca)
        if any(admin_id in user_role_ids for admin_id in ADMIN_ROLE_IDS):
            continue
        pure_sellers.append(member)
    return pure_sellers

async def run_daily_promo_settlement(guild: discord.Guild, date_str: str):
    if not PLUS_MINUS_CHANNEL_ID:
        return
    pm_channel = guild.get_channel(PLUS_MINUS_CHANNEL_ID)
    seller_role = guild.get_role(SELLER_ROLE_ID)
    if not pm_channel or not seller_role:
        return

    sellers = get_pure_sellers(guild)
    if not sellers:
        return

    day_record = daily_promos.get(date_str, {})
    results = []

    for member in sellers:
        times = day_record.get(member.id, [])
        if len(times) > 0:
            results.append(f"➕ **PLUS** | {member.mention} — wysłał **{len(times)}x** promo (`{', '.join(times)}`)")
        else:
            seller_minuses[member.id] = seller_minuses.get(member.id, 0) + 1
            m_count = seller_minuses[member.id]
            if m_count >= 2:
                try:
                    await member.remove_roles(seller_role, reason="2 minusy za brak promo — automatyczna degradacja")
                    seller_minuses[member.id] = 0
                    results.append(f"➖ **MINUS (2/2 — LOTA!)** | {member.mention} — brak promo dzisiaj! **Zdegradowano z rangi Sprzedawca.**")
                except discord.Forbidden:
                    results.append(f"➖ **MINUS (2/2 — LOTA!)** | {member.mention} — brak promo dzisiaj! *(Przesuń rolę bota wyżej)*")
            else:
                results.append(f"➖ **MINUS ({m_count}/2)** | {member.mention} — brak promo dzisiaj! ⚠️ **Uwaga: 2 minusy = lota z rangi Sprzedawca!**")

    embed = discord.Embed(
        title=f"📊 Podsumowanie Promo • {date_str}",
        description="\n\n".join(results),
        color=discord.Color.gold()
    )
    embed.set_footer(text="ObsShop • Automatyczny system Plusów i Minusów (2 minusy = lota)")
    mentions_all = " ".join(m.mention for m in sellers)
    await pm_channel.send(content=mentions_all, embed=embed)

class ObsShopBot(commands.Bot):
    def __init__(self):
        super().__init__(command_prefix="!", intents=intents)

    async def setup_hook(self):
        self.add_view(TicketSelectView())
        self.add_view(CloseTicketView())
        self.add_view(TicketCustomRoleStartView())
        self.add_view(TicketColorStartView())
        self.add_view(CreateOfferPanelView())
        self.add_view(FilterOffersView())
        self.add_view(ProposalButtonView())
        self.add_view(OpiniaPVView())
        self.daily_promo_check.start()
        await self.tree.sync()

    @tasks.loop(minutes=1)
    async def daily_promo_check(self):
        global last_settled_date
        now_pl = discord.utils.utcnow() + datetime.timedelta(hours=1)
        if now_pl.hour == 23 and now_pl.minute == 55:
            date_str = now_pl.strftime("%d.%m.%Y")
            if last_settled_date != date_str:
                last_settled_date = date_str
                for guild in self.guilds:
                    await run_daily_promo_settlement(guild, date_str)

    @daily_promo_check.before_loop
    async def before_promo_check(self):
        await self.wait_until_ready()

bot = ObsShopBot()

@bot.event
async def on_ready():
    global ticket_counter
    for guild in bot.guilds:
        for ch in guild.text_channels:
            if ch.name.startswith("ticket-"):
                try:
                    num = int(ch.name.split("-")[1])
                    if num > ticket_counter:
                        ticket_counter = num
                except (IndexError, ValueError):
                    pass
        try:
            invites = await guild.invites()
            invite_cache[guild.id] = {inv.code: inv.uses for inv in invites}
            for inv in invites:
                if inv.inviter:
                    stats = get_stats(inv.inviter.id)
                    if stats["joins"] == 0:
                        stats["joins"] = inv.uses
        except discord.Forbidden:
            pass
    print(f"Zalogowano jako {bot.user} | ObsShop 24/7 gotowy!")

@bot.event
async def on_message(message: discord.Message):
    if message.author.bot or not message.guild:
        return

    if message.channel.id in [PROMO_LOG_CHANNEL_ID, AD_CHANNEL_ID]:
        user_roles = [r.id for r in message.author.roles]
        if SELLER_ROLE_ID in user_roles and not any(admin_id in user_roles for admin_id in ADMIN_ROLE_IDS):
            is_forwarded = bool(getattr(message, "message_snapshots", None)) or (message.reference is not None)
            has_text_or_image = len(message.content.strip()) > 10 or len(message.attachments) > 0

            if is_forwarded or has_text_or_image:
                now_pl = discord.utils.utcnow() + datetime.timedelta(hours=1)
                date_str = now_pl.strftime("%d.%m.%Y")
                time_str = now_pl.strftime("%H:%M")

                day_record = daily_promos.setdefault(date_str, {})
                day_record.setdefault(message.author.id, []).append(time_str)
                try:
                    await message.add_reaction("✅")
                except discord.Forbidden:
                    pass

    if len(message.attachments) > 0 and (message.channel.category_id == TICKET_CATEGORY_ID or message.channel.name.startswith(("ticket-", "unikalna-", "własna-", "kolor-"))):
        prize = None
        found_msg_id = None
        drop_ch = message.guild.get_channel(DROP_CHANNEL_ID)
        if drop_ch:
            async for hist_msg in drop_ch.history(limit=80):
                if hist_msg.author.id != bot.user.id or not hist_msg.embeds or hist_msg.id in claimed_drop_msg_ids:
                    continue
                emb = hist_msg.embeds[0]
                if emb.title == "✅ Wygrana" and message.author.mention in (emb.description or ""):
                    for line in (emb.description or "").splitlines():
                        if "Nagroda:" in line:
                            prize = line.split("Nagroda:")[1].replace("*", "").strip()
                            found_msg_id = hist_msg.id
                            break
                if prize:
                    break

        if not prize:
            return await message.channel.send(
                f"❌ **Coś jest nie tak!** {message.author.mention}, nie znalazłem żadnej nowej wygranej przypisanej do Twojego konta na kanale <#{DROP_CHANNEL_ID}> (albo ta nagroda została już odebrana). Upewnij się, że wysyłasz właściwy screen!"
            )
 
        unique_role_names = ["Szczęściarz", "VIP", "Elita", "Legenda Ana Shop"]
        matched_role_name = next((r_name for r_name in unique_role_names if r_name.lower() in prize.lower()), None)

        if matched_role_name:
            target_role = next((r for r in message.guild.roles if matched_role_name.lower() in r.name.lower()), None)
            if target_role:
                try:
                    await message.author.add_roles(target_role, reason="Automatyczny odbiór unikalnej rangi z /drop")
                    claimed_drop_msg_ids.add(found_msg_id)
                    last_drop_wins.pop(message.author.id, None)
                    await message.channel.send(
                        f"✅ {message.author.mention}, dostałeś swoją unikalną rangę {target_role.mention}! 🔒 Ticket zamknie się automatycznie za **15 sekund**, a zapis rozmowy wyślę Ci na PV."
                    )
                    asyncio.create_task(auto_close_ticket_after_15s(message.channel, message.author))
                except discord.Forbidden:
                    await message.channel.send("❌ Przesuń rolę bota `Admin ObsShop` wyżej niż rangi nagród!")
        elif "kolor nicku" in prize.lower():
            claimed_drop_msg_ids.add(found_msg_id)
            view = discord.ui.View(timeout=None)
            btn = discord.ui.Button(label="🎨 Ustaw swój kolor nicku", style=discord.ButtonStyle.primary)
            btn.callback = lambda inter: inter.response.send_modal(ClaimColorModal())
            view.add_item(btn)
            await message.channel.send(f"✅ Screen i kanał `/drop` zweryfikowane (**{prize}**)! Kliknij przycisk poniżej, aby wybrać swój kolor:", view=view)
        elif "własna ranga" in prize.lower():
            claimed_drop_msg_ids.add(found_msg_id)
            view = discord.ui.View(timeout=None)
            btn = discord.ui.Button(label="🏷️ Stwórz swoją własną rangę", style=discord.ButtonStyle.success)
            btn.callback = lambda inter: inter.response.send_modal(ClaimCustomRoleModal())
            view.add_item(btn)
            await message.channel.send(f"✅ Screen i kanał `/drop` zweryfikowane (**{prize}**)! Kliknij przycisk poniżej i wpisz nazwę oraz kolor swojej wymarzonej rangi:", view=view)
        else:
            await message.channel.send(
                f"❌ **Coś jest nie tak!** Twoja ostatnia wygrana na <#{DROP_CHANNEL_ID}> to **{prize}** (a nie unikalna ranga, własna rola ani kolor nicku). Jeśli chcesz odebrać kasę LF lub rabat, poczekaj na sprzedawcę **ObsShop**!"
            )

    await bot.process_commands(message)

@bot.event
async def on_invite_create(invite: discord.Invite):
    invite_cache.setdefault(invite.guild.id, {})[invite.code] = invite.uses

@bot.event
async def on_invite_delete(invite: discord.Invite):
    if invite.guild.id in invite_cache:
        invite_cache[invite.guild.id].pop(invite.code, None)

@bot.tree.command(name="start", description="Rozpoczyna akcję promo i pinguje wyłącznie zwykłych sprzedawców")
@is_owner_or_deputy()
async def start_promo(interaction: discord.Interaction):
    pm_channel = interaction.guild.get_channel(PLUS_MINUS_CHANNEL_ID) or interaction.channel
    sellers = get_pure_sellers(interaction.guild)
    if not sellers:
        return await interaction.response.send_message("📊 Nie znaleziono żadnych zwykłych sprzedawców (bez rang administracyjnych).", ephemeral=True)

    mentions = " ".join(m.mention for m in sellers)
    embed = discord.Embed(
        title="📣 START AKCJI PROMO • ObsShop",
        description=(
            f"Przypominamy o wrzuceniu reklamy serwera na <#{PROMO_LOG_CHANNEL_ID}> (screen lub przekazanie dalej z <#{AD_CHANNEL_ID}>)!\n\n"
            "• **Podsumowanie dnia:** codziennie o **23:55**\n"
            "• **Brak promo:** `➖ MINUS` (**2 minusy = automatyczna degradacja z rangi Sprzedawca!**)"
        ),
        color=discord.Color.green()
    )
    embed.set_footer(text=f"Uruchomił: {interaction.user.name}")
    await pm_channel.send(content=mentions, embed=embed)
    await interaction.response.send_message(f"✅ Wysłano ping startowy dla **{len(sellers)}** sprzedawców na {pm_channel.mention}!", ephemeral=True)
@bot.event
async def on_raw_reaction_add(payload: discord.RawReactionActionEvent):
    if payload.user_id == bot.user.id:
        return
    guild = bot.get_guild(payload.guild_id)
    if not guild:
        return
    channel = guild.get_channel(payload.channel_id)
    if not channel:
        return
    try:
        message = await channel.fetch_message(payload.message_id)
    except discord.NotFound:
        return

    if message.author.id != bot.user.id or not message.embeds:
        return

    member = payload.member or guild.get_member(payload.user_id)
    if not member:
        return

    emoji = str(payload.emoji)
    title = message.embeds[0].title or ""

    try:
        if emoji == "✅" and title == "Siema mordo":
            role = guild.get_role(VERIFY_ROLE_ID)
            if role and role not in member.roles:
                await member.add_roles(role, reason="Weryfikacja reakcją ✅")
        elif title == "Wybierz z czego chcesz otrzymywać powiadomienia":
            role_map = {
                "📢": "Ogłoszenia",
                "📜": "Regulamin",
                "🎁": "Konkursy",
                "🤝": "Współpraca",
                "💰": "Cennik",
            }
            if emoji in role_map:
                role = await get_or_create_role(guild, role_map[emoji])
                await member.add_roles(role, reason=f"Auto-rola {role_map[emoji]}")
    except discord.Forbidden:
        pass

@bot.event
async def on_raw_reaction_remove(payload: discord.RawReactionActionEvent):
    if payload.user_id == bot.user.id:
        return
    guild = bot.get_guild(payload.guild_id)
    if not guild:
        return
    channel = guild.get_channel(payload.channel_id)
    if not channel:
        return
    try:
        message = await channel.fetch_message(payload.message_id)
    except discord.NotFound:
        return

    if message.author.id != bot.user.id or not message.embeds:
        return

    member = guild.get_member(payload.user_id)
    if not member:
        return

    emoji = str(payload.emoji)
    title = message.embeds[0].title or ""

    try:
        if emoji == "✅" and title == "Siema mordo":
            role = guild.get_role(VERIFY_ROLE_ID)
            if role and role in member.roles:
                await member.remove_roles(role, reason="Odkliknięcie weryfikacji ✅")
        elif title == "Wybierz z czego chcesz otrzymywać powiadomienia":
            role_map = {
                "📢": "Ogłoszenia",
                "📜": "Regulamin",
                "🎁": "Konkursy",
                "🤝": "Współpraca",
                "💰": "Cennik",
            }
            if emoji in role_map:
                role = await get_or_create_role(guild, role_map[emoji])
                await member.remove_roles(role, reason=f"Zdjęcie auto-roli {role_map[emoji]}")
    except discord.Forbidden:
        pass

@bot.event
async def on_member_join(member: discord.Member):
    try:
        new_invites = await member.guild.invites()
        old_invites = invite_cache.get(member.guild.id, {})
        used_inviter = None
        for inv in new_invites:
            if inv.uses > old_invites.get(inv.code, 0):
                used_inviter = inv.inviter
                break
        invite_cache[member.guild.id] = {inv.code: inv.uses for inv in new_invites}

        if used_inviter:
            member_inviter[member.id] = used_inviter.id
            stats = get_stats(used_inviter.id)
            if (discord.utils.utcnow() - member.created_at).days < 7:
                stats["fake"] += 1
            else:
                stats["joins"] += 1
    except discord.Forbidden:
        pass

    channel = member.guild.get_channel(WELCOME_CHANNEL_ID)
    if channel:
        await channel.send(f"Siema {member.mention}! 👋 Witamy na **ObsShop**! Jesteś naszym **{member.guild.member_count}** użytkownikiem!")

@bot.event
async def on_member_remove(member: discord.Member):
    if member.id in member_inviter:
        inviter_id = member_inviter.pop(member.id)
        get_stats(inviter_id)["leaves"] += 1

    channel = member.guild.get_channel(WELCOME_CHANNEL_ID)
    if channel:
        await channel.send(f"Gracz **{member.name}** opuścił serwer **ObsShop**. Żegnaj! 👋")

# ================= KOMENDY RYNKU I MIDDLEMANA =================

@bot.tree.command(name="panel-oferty", description="Wysyła panel tworzenia ogłoszeń na #stwórz-ogłoszenie")
@is_admin_staff()
async def panel_oferty(interaction: discord.Interaction):
    target = interaction.guild.get_channel(CREATE_OFFER_CHANNEL_ID) or interaction.channel
    embed = discord.Embed(
        title="🛒 ObsShop • Oferty",
        description=(
            "**Masz coś do sprzedania? Wystaw to tutaj!**\n\n"
            "**📋 Jak to działa?**\n"
            f"**1.** Kliknij **Stwórz ogłoszenie sprzedaży** poniżej\n"
            "**2.** Podaj nick z Minecrafta, nazwę, opis i cenę przedmiotu\n"
            f"**3.** Ogłoszenie trafi na <#{MARKET_OFFERS_CHANNEL_ID}> z wątkiem do negocjacji\n"
            "**4.** Dogadałeś się? Wpisz **`/ustaw`** w wątku — middleman przeprowadzi wymianę\n\n"
            "**🤝 Bezpieczna wymiana**\n"
            "Middleman odbiera przedmiot i zapłatę od obu stron, a potem przekazuje je dalej.\n"
            "Prowizja: **1k + 2% wartości wymiany**\n\n"
            "**📌 Zasady**\n"
            "• Jedno aktywne ogłoszenie na osobę — usuniesz je **`/usun-ogloszenie`**\n"
            "• Sprzedający może wyrzucić gracza z wątku komendą **`/wyrzuc`**"
        ),
        color=discord.Color.purple()
    )
    embed.set_footer(text="Handluj bezpiecznie — zawsze przez middlemana ObsShop.")
    await target.send(embed=embed, view=CreateOfferPanelView())
    await interaction.response.send_message(f"✅ Wysłano panel tworzenia ofert na {target.mention}!", ephemeral=True)

@bot.tree.command(name="panel-filtruj", description="Wysyła panel przeglądania i sortowania ofert na #filtruj-oferty")
@is_admin_staff()
async def panel_filtruj(interaction: discord.Interaction):
    target = interaction.guild.get_channel(FILTER_OFFERS_CHANNEL_ID) or interaction.channel
    embed = discord.Embed(
        title="🛍️ Przeglądaj oferty",
        description=(
            "Wybierz sortowanie z listy poniżej.\n\n"
            "📈 **Od najdroższych**\n"
            "Najpierw najwyższe ceny\n\n"
            "📉 **Od najtańszych**\n"
            "Najpierw najniższe ceny\n\n"
            "✨ **Od najnowszych**\n"
            "Najświeższe ogłoszenia na górze\n\n"
            "⏳ **Od najstarszych**\n"
            "Najdłużej wystawione na górze\n\n"
            "💬 **Jak dołączyć?**\n"
            "Wybierz ofertę z listy, a bot da Ci link prosto do jej wątku negocjacji."
        ),
        color=discord.Color.purple()
    )
    embed.set_footer(text="Widać tylko aktywne oferty — sprzedane i usunięte znikają same.")
    await target.send(embed=embed, view=FilterOffersView())
    await interaction.response.send_message(f"✅ Wysłano panel filtrowania ofert na {target.mention}!", ephemeral=True)

@bot.tree.command(name="panel-powiadomienia-oferty", description="Wysyła przycisk powiadomień o ofertach na #powiadomienia-oferty")
@is_admin_staff()
async def panel_powiadomienia_oferty(interaction: discord.Interaction):
    target = interaction.guild.get_channel(OFFER_NOTIFY_CHANNEL_ID) or interaction.channel
    embed = discord.Embed(
        title="🔔 ObsShop × Powiadomienia",
        description=(
            "❓ Jeśli chcesz otrzymywać powiadomienia o nowych ofertach na rynku, kliknij **przycisk** poniżej!\n\n"
            "Kliknij ponownie, aby wyłączyć powiadomienia."
        ),
        color=discord.Color.dark_theme()
    )
    await target.send(embed=embed, view=OfferNotifyButtonView())
    await interaction.response.send_message(f"✅ Wysłano panel powiadomień o ofertach na {target.mention}!", ephemeral=True)

@bot.tree.command(name="ustaw", description="Wzywa Middlemana ObsShop do wątku negocjacji")
async def ustaw(interaction: discord.Interaction):
    if not isinstance(interaction.channel, discord.Thread) or interaction.channel.parent_id != MARKET_OFFERS_CHANNEL_ID:
        return await interaction.response.send_message("❌ Tej komendy używaj wyłącznie wewnątrz wątku ogłoszenia na `#oferty-rynek`!", ephemeral=True)

    staff_pings = " ".join(f"<@&{r_id}>" for r_id in STAFF_ROLE_IDS)
    embed = discord.Embed(
        title="🤝 Wezwano Middlemana • ObsShop",
        description=(
            f"{interaction.user.mention} prosi o przeprowadzenie bezpiecznej wymiany!\n\n"
            "• Obie strony podają swoje **nicki z Minecrafta** oraz **co przekazują**.\n"
            "• Middleman odbiera przedmiot oraz kasę LF (prowizja: **1k + 2%**), a następnie przekazuje dalej."
        ),
        color=discord.Color.gold()
    )
    await interaction.response.send_message(content=staff_pings, embed=embed)

@bot.tree.command(name="wyrzuc", description="Autor ogłoszenia może wyrzucić gracza ze swojego wątku negocjacji")
@app_commands.describe(gracz="Kogo wyrzucić z wątku")
async def wyrzuc(interaction: discord.Interaction, gracz: discord.Member):
    if not isinstance(interaction.channel, discord.Thread) or interaction.channel.parent_id != MARKET_OFFERS_CHANNEL_ID:
        return await interaction.response.send_message("❌ Tej komendy używaj wyłącznie w wątku ogłoszenia!", ephemeral=True)

    offer_entry = next((info for info in active_market_offers.values() if info["thread_id"] == interaction.channel.id), None)
    user_roles = [r.id for r in interaction.user.roles]
    is_staff = any(r_id in user_roles for r_id in ADMIN_ROLE_IDS)

    if not offer_entry or (offer_entry["author_id"] != interaction.user.id and not is_staff):
        return await interaction.response.send_message("❌ Tylko autor tego ogłoszenia może wyrzucać graczy z wątku!", ephemeral=True)

    await interaction.channel.remove_user(gracz)
    await interaction.response.send_message(f"👢 Wyrzucono użytkownika {gracz.mention} z tego wątku negocjacji.")

@bot.tree.command(name="usun-ogloszenie", description="Usuwa Twoje ogłoszenie z rynku i zamyka wątek")
async def usun_ogloszenie(interaction: discord.Interaction):
    user_roles = [r.id for r in interaction.user.roles]
    is_staff = any(r_id in user_roles for r_id in ADMIN_ROLE_IDS)

    found_oid = None
    for oid, info in list(active_market_offers.items()):
        if isinstance(interaction.channel, discord.Thread) and info["thread_id"] == interaction.channel.id:
            if info["author_id"] == interaction.user.id or is_staff:
                found_oid = oid
                break
        elif info["author_id"] == interaction.user.id:
            found_oid = oid
            break

    if not found_oid:
        return await interaction.response.send_message("❌ Nie masz żadnego aktywnego ogłoszenia do usunięcia!", ephemeral=True)

    info = active_market_offers.pop(found_oid)
    market_ch = interaction.guild.get_channel(MARKET_OFFERS_CHANNEL_ID)
    if market_ch:
        try:
            msg = await market_ch.fetch_message(info["msg_id"])
            await msg.delete()
        except discord.NotFound:
            pass

    thread = interaction.guild.get_thread(info["thread_id"])
    await interaction.response.send_message(f"🗑️ Usunięto **Ofertę #{found_oid}** z rynku!", ephemeral=True)
    if thread:
        await thread.edit(archived=True, locked=True)

# ================= PANEL SERWERA: WERYFIKACJA, AUTO-ROLE, REGULAMIN, JAK KUPIĆ, PŁATNOŚCI =================

@bot.tree.command(name="weryfikacja", description="Wysyła panel weryfikacji z reakcją ✅")
@is_admin_staff()
async def weryfikacja(interaction: discord.Interaction):
    embed = discord.Embed(title="Siema mordo", description="Kliknij reakcję ✅ poniżej, aby zweryfikować swoje konto i odblokować resztę kanałów na serwerze.", color=discord.Color.dark_theme())
    msg = await interaction.channel.send(embed=embed)
    await msg.add_reaction("✅")
    await interaction.response.send_message("✅ Wysłano panel weryfikacji!", ephemeral=True)

@bot.tree.command(name="autorole", description="Wysyła jedną wiadomość z wyborem powiadomień na #auto-role")
@is_admin_staff()
async def autorole(interaction: discord.Interaction):
    target = interaction.guild.get_channel(AUTOROLE_CHANNEL_ID) or interaction.channel
    embed = discord.Embed(
        title="Wybierz z czego chcesz otrzymywać powiadomienia",
        description=(
            "📢 - **ogłoszenia**\n"
            "📜 - **regulamin**\n"
            "🎁 - **konkursy**\n"
            "🤝 - **współpraca**\n"
            "💰 - **cennik**"
        ),
        color=discord.Color.green()
    )
    msg = await target.send(embed=embed)
    for emoji in ["📢", "📜", "🎁", "🤝", "💰"]:
        await msg.add_reaction(emoji)
    await interaction.response.send_message(f"✅ Wysłano panel auto-ról na {target.mention}!", ephemeral=True)

@bot.tree.command(name="regulamin", description="Wysyła regulamin serwera ObsShop z logo na dole")
@app_commands.describe(link_do_logo="Opcjonalnie własny link do obrazka logo (zostaw puste, aby użyć ikony serwera)")
@is_admin_staff()
async def regulamin(interaction: discord.Interaction, link_do_logo: str = None):
    embed = discord.Embed(
        title="📜 Regulamin serwera ObsShop",
        description=(
            "**1. Zasady ogólne**\n"
            "**1.1.** Zakaz wyzywania, obrażania innych użytkowników wyjątkiem Ukrainców, floodowania oraz spamowania na czatach.\n"
            "**1.2.** Tworzenie ticketów bez potrzeby lub dla żartów będzie karane przez administrację.\n"
            "**1.3.** Administracja ma prawo do wyciszania, wyrzucania oraz banowania członków łamiących zasady.\n"
            "**1.4.** Zawsze można odwołać się od nadanej kary w tickecie, ale nie gwarantuje to jej zdjęcia.\n"
            "**1.5.** Nadużywanie funkcji serwera oraz komend bota jest zabronione.\n"
            "**1.6.** Wykorzystywanie błędów serwera lub bota jest zakazane.\n"
            "**1.7.** Zakaz reklamowania innych serwerów i sklepów bez zgody Właściciela.\n"
            "**1.8.** Zakaz wysyłania podejrzanych linków, wirusów oraz ofert z niewiarygodnych stron.\n\n"
            "**2. Bezpieczeństwo i handel (Anarchia LF)**\n"
            "**2.1.** Regulamin może zostać zaktualowany przez administrację — śledź kanał ogłoszeń.\n"
            "**2.2.** Nie udostępniaj swoich danych osobowych ani haseł.\n"
            "**2.3.** Zakaz ustawiania obraźliwych avatarów, banerów oraz nicków.\n"
            "**2.4.** Organizowanie konkursów lub turniejów wymaga zgody Właściciela lub Administratora.\n"
            "**2.5.** Kontakt ze sprzedawcami i administracją odbywa się wyłącznie przez system ticketów (pisanie na PV może pozostać bez odpowiedzi).\n"
            "**2.6.** Wszystkie transakcje za kasę LF nagrywaj dla własnego bezpieczeństwa.\n"
            "**2.7.** Jeżeli zauważysz, że ktoś łamie regulamin lub próbuje oszukiwać, zgłoś to w tickecie.\n"
            "**2.8.** Administracja ma prawo ukarać użytkownika również za zachowanie niewymienione wprost w regulaminie, jeśli szkodzi ono społeczności."
        ),
        color=discord.Color.purple()
    )
    logo_url = link_do_logo or (interaction.guild.icon.url if interaction.guild.icon else None)
    if logo_url:
        embed.set_image(url=logo_url)
    await interaction.channel.send(embed=embed)
    await interaction.response.send_message("✅ Wysłano regulamin!", ephemeral=True)

@bot.tree.command(name="jak-kupic", description="Wysyła gotowy poradnik jak kupić na kanał #jak-kupić")
@is_admin_staff()
async def jak_kupic(interaction: discord.Interaction):
    target = interaction.guild.get_channel(HOWTOBUY_CHANNEL_ID) or interaction.channel
    embed = discord.Embed(
        title="🛒 Jak dokonać zakupu w ObsShop? (Anarchia LF)",
        description=(
            f"**1.** Sprawdź naszą aktualną ofertę na kanale <#{SHOP_CHANNEL_ID}> oraz okazje na <#{PROMO_CHANNEL_ID}>.\n"
            "**2.** Przejdź na kanał od ticketów i wybierz z listy kategorię **🛒 Zakup**.\n"
            "**3.** W tickecie napisz **co chcesz kupić**, podaj **ilość kasy LF** oraz swój **nick z serwera Anarchia**.\n"
            "**4.** Poczekaj na sprzedawcę **ObsShop** — robimy wymianę na **spawnie** lub przez **`/gift`**.\n"
            "**5.** Po udanej wymianie zostaw nam opinię komendą **`/legit`**! 💚"
        ),
        color=discord.Color.green()
    )
    embed.set_footer(text="ObsShop • Bezpieczne zakupy za kasę LF")
    await target.send(embed=embed)
    await interaction.response.send_message(f"✅ Wysłano poradnik na {target.mention}!", ephemeral=True)

@bot.tree.command(name="metody-platnosci", description="Wysyła listę akceptowanych metod płatności w ObsShop")
@is_admin_staff()
async def metody_platnosci(interaction: discord.Interaction):
    embed = discord.Embed(
        title="💳 Metody Płatności • ObsShop (Anarchia)",
        description=(
            "Poniżej znajdziesz wszystkie akceptowane formy płatności w naszym sklepie:\n\n"
            "💰 **Kasa w grze (Anarchia LF)**\n"
            "• Przelew na serwerze (`przez /gift`) lub bezpośrednia wymiana na spawnie.\n\n"
            "🎁 **Itemy / Klucze / Vouchery (Wymiana)**\n"
            "• Możliwość wymiany item za item lub dopłaty w wartościowych przedmiotach (po wycenie w tickecie).\n\n"
            "🤝 **Bezpieczne przekazanie**\n"
            "• Każdą transakcję realizujemy na **spawnie** lub przez komendę **`/gift`** w obecności sprzedawcy **ObsShop**."
        ),
        color=discord.Color.gold()
    )
    if interaction.guild.icon:
        embed.set_thumbnail(url=interaction.guild.icon.url)
    embed.set_footer(text="ObsShop • Płatności realizujemy wyłącznie przez tickety!")
    await interaction.channel.send(embed=embed)
    await interaction.response.send_message("✅ Wysłano panel metod płatności!", ephemeral=True)

@bot.tree.command(name="tickety", description="Wysyła panel ticketów z rozwijaną listą wyboru")
@is_admin_staff()
async def tickety(interaction: discord.Interaction):
    embed = discord.Embed(
        title="ObsShop • TICKETY",
        description="Chcesz kupić lub sprzedać itemy za kasę LF? A może masz inne pytanie?\n\nAby otworzyć ticket, rozwiń listę poniżej i wybierz odpowiednią kategorię!\nPo wybraniu kategorii opisz dokładnie swoją sprawę i poczekaj na odpowiedź administracji ObsShop.",
        color=discord.Color.green()
    )
    embed.set_footer(text="ObsShop • System Ticketów Anarchia")
    await interaction.channel.send(embed=embed, view=TicketSelectView())
    await interaction.response.send_message("✅ Wysłano panel ticketów!", ephemeral=True)

# ================= SKLEP, PRZECENY, SCAMERZY, LEGIT, LOGI =================

class ShopModal(discord.ui.Modal, title="Ustaw cennik ObsShop (#cennik)"):
    naglowek = discord.ui.TextInput(label="Tytuł oferty", default="💰 Cennik ObsShop • Anarchia LF", max_length=100)
    produkty = discord.ui.TextInput(label="Przedmioty i ceny (każdy w nowej linijce)", style=discord.TextStyle.paragraph, placeholder="• Farma dripów 100x100 — 100k LF\n• Set 4/3 + Miecz — 250k LF", max_length=2000)
    stopka = discord.ui.TextInput(label="Stopka (opcjonalnie)", default="Aby kupić, otwórz ticket w kategorii Zakup!", required=False, max_length=150)

    async def on_submit(self, interaction: discord.Interaction):
        target = interaction.guild.get_channel(SHOP_CHANNEL_ID) or interaction.channel
        embed = discord.Embed(title=self.naglowek.value, description=self.produkty.value, color=discord.Color.gold())
        if self.stopka.value:
            embed.set_footer(text=self.stopka.value)
        await target.send(embed=embed)
        await interaction.response.send_message(f"✅ Opublikowano cennik na {target.mention}!", ephemeral=True)

@bot.tree.command(name="sklep", description="Wysyła cennik na kanał #cennik")
@is_admin_staff()
async def sklep(interaction: discord.Interaction):
    await interaction.response.send_modal(ShopModal())

class PromoModal(discord.ui.Modal, title="Dodaj przecenę (#przeceny)"):
    opis = discord.ui.TextInput(label="Treść promocji (co i za ile)", style=discord.TextStyle.paragraph, placeholder="np. Sprzedam farmę pickli z 2 spawnerami za 40k! Pisać ticket!", max_length=1500)
    ping = discord.ui.TextInput(label="Czy oznaczyć @everyone? (tak lub nie)", default="nie", max_length=5)

    async def on_submit(self, interaction: discord.Interaction):
        target = interaction.guild.get_channel(PROMO_CHANNEL_ID) or interaction.channel
        embed = discord.Embed(title="💛 PRZECENA • ObsShop", description=self.opis.value, color=discord.Color.yellow())
        embed.set_footer(text=f"Wystawił: {interaction.user.name} • Otwórz ticket, aby kupić!")
        content = "@everyone" if self.ping.value.lower() == "tak" else None
        await target.send(content=content, embed=embed)
        await interaction.response.send_message(f"✅ Opublikowano przecenę na {target.mention}!", ephemeral=True)

@bot.tree.command(name="przecena", description="Wysyła przecenę na kanał #przeceny")
@is_any_staff()
async def przecena(interaction: discord.Interaction):
    await interaction.response.send_modal(PromoModal())

class MarketModal(discord.ui.Modal, title="Ogłoszenie Sprzedam / Kupię (Ekipa)"):
    typ = discord.ui.TextInput(label="Typ (SPRZEDAM lub KUPIĘ)", default="SPRZEDAM", max_length=20)

    tresc = discord.ui.TextInput(label="Opis oferty i cena w LF", style=discord.TextStyle.paragraph, placeholder="np. Zrobię farmę skorupy żółwia na zamówienie — 25k LF.", max_length=1500)
    ping = discord.ui.TextInput(label="Czy oznaczyć @everyone? (tak lub nie)", default="nie", max_length=5)

    async def on_submit(self, interaction: discord.Interaction):
        target = interaction.guild.get_channel(MARKET_CHANNEL_ID) or interaction.channel
        embed = discord.Embed(title=f"🛒 {self.typ.value.upper()} • ObsShop", description=self.tresc.value, color=discord.Color.blurple())
        embed.set_footer(text=f"Ogłoszenie od: {interaction.user.name}")
        content = "@everyone" if self.ping.value.lower() == "tak" else None
        await target.send(content=content, embed=embed)
        await interaction.response.send_message(f"✅ Opublikowano ogłoszenie na {target.mention}!", ephemeral=True)

@bot.tree.command(name="sprzedam-kupie", description="Wysyła ofertę ekipy na kanał #sprzedam-kupie")
@is_any_staff()
async def sprzedam(interaction: discord.Interaction):
    await interaction.response.send_modal(MarketModal())

class ScamerModal(discord.ui.Modal, title="Zgłoś Scamera (#scamerzy)"):
    kto = discord.ui.TextInput(label="Nick / nazwa scamera lub sklepu", placeholder="np. @nick lub NazwaShopu", max_length=100)
    powod = discord.ui.TextInput(label="Opis sytuacji (co zrobił)", style=discord.TextStyle.paragraph, placeholder="Opisz dokładnie za co trafia na listę scamerów...", max_length=1500)
    ping = discord.ui.TextInput(label="Czy oznaczyć @everyone? (tak lub nie)", default="tak", max_length=5)

    async def on_submit(self, interaction: discord.Interaction):
        target = interaction.guild.get_channel(SCAMERS_CHANNEL_ID) or interaction.channel
        embed = discord.Embed(title=f"🚫 SCAMER: {self.kto.value}", description=self.powod.value, color=discord.Color.red())
        embed.set_footer(text=f"Zgłoszone przez administrację ObsShop ({interaction.user.name})")
        content = "@everyone" if self.ping.value.lower() == "tak" else None
        await target.send(content=content, embed=embed)
        await interaction.response.send_message(f"✅ Opublikowano ostrzeżenie na {target.mention}!", ephemeral=True)

@bot.tree.command(name="scamer", description="Wysyła ostrzeżenie na kanał #scamerzy")
@is_admin_staff()
async def scamer(interaction: discord.Interaction):
    await interaction.response.send_modal(ScamerModal())

@bot.tree.command(name="legit", description="Wystaw Legit Check po udanej wymianie w ObsShop")
@app_commands.describe(kupujacy="Kto kupił", sprzedawca="Kto sprzedał", zakup="Co kupiono", kwota="Za ile kasy LF", anonimowo="Czy ukryć kupującego?")
@app_commands.choices(anonimowo=[app_commands.Choice(name="Nie", value="nie"), app_commands.Choice(name="Tak (Anonimowo)", value="tak")])
async def legit(interaction: discord.Interaction, kupujacy: discord.Member, sprzedawca: discord.Member, zakup: str, kwota: str, anonimowo: str = "nie"):
    target_channel = interaction.guild.get_channel(LEGIT_CHANNEL_ID) if LEGIT_CHANNEL_ID else interaction.channel
    buyer_text = "Anonimowo" if anonimowo == "tak" else kupujacy.mention
    embed = discord.Embed(title="ObsShop • Legitcheck", description="Dziękujemy za zakup!", color=discord.Color.dark_theme())
    embed.add_field(name="Kupujący", value=buyer_text, inline=True)
    embed.add_field(name="Sprzedawca", value=sprzedawca.mention, inline=True)
    embed.add_field(name="\u200b", value="\u200b", inline=True)
    embed.add_field(name="Zakup", value=zakup, inline=False)
    embed.add_field(name="Kwota", value=kwota, inline=True)
    embed.add_field(name="Płatność", value="Kasa LF", inline=True)
    embed.add_field(name="\u200b", value="\u200b", inline=True)
    embed.set_footer(text="Zakup potwierdzony przez klienta")
    await target_channel.send(embed=embed)
    await interaction.response.send_message(f"✅ Legit Check został wysłany na {target_channel.mention}!", ephemeral=True)

class SalesLogModal(discord.ui.Modal, title="Zapisz sprzedaż (Podatek 25%)"):
    przedmiot = discord.ui.TextInput(label="Co sprzedałeś?", placeholder="np. 6 shulkerow blokow dripow", max_length=150)
    kwota = discord.ui.TextInput(label="Kwota sprzedaży (np. 36000 lub 36k)", placeholder="36000", max_length=20)

    async def on_submit(self, interaction: discord.Interaction):
        try:
            kwota_liczba = int(self.kwota.value.lower().replace(" ", "").replace("k", "000"))
        except ValueError:
            return await interaction.response.send_message("❌ Wpisz poprawną liczbę w polu Kwota!", ephemeral=True)
        podatek = int(kwota_liczba * 0.25)
        target_channel = interaction.guild.get_channel(SALES_LOG_CHANNEL_ID) if SALES_LOG_CHANNEL_ID else interaction.channel
        embed = discord.Embed(title="📦 Log Sprzedaży • ObsShop", color=discord.Color.orange())
        embed.add_field(name="👤 Sprzedawca:", value=interaction.user.mention, inline=True)
        embed.add_field(name="🛒 Przedmiot:", value=self.przedmiot.value, inline=True)
        embed.add_field(name="💰 Kwota:", value=f"**{kwota_liczba:,}** LF".replace(",", " "), inline=True)
        embed.add_field(name="🧾 Podatek (25% do oddania):", value=f"**{podatek:,}** LF".replace(",", " "), inline=False)
        embed.set_footer(text="ObsShop • Rozliczenie sprzedawców")
        await target_channel.send(embed=embed)
        await interaction.response.send_message(f"✅ Zapisano log na {target_channel.mention}! Podatek 25%: **{podatek}** LF.", ephemeral=True)

@bot.tree.command(name="log-sprzedazy", description="Zapisuje sprzedaż i oblicza 25% podatku")
@is_any_staff()
async def log_sprzedazy(interaction: discord.Interaction):
    await interaction.response.send_modal(SalesLogModal())

# ================= KONKURSY, DROP (5K-15K LF + RABATY), INVITES =================

@bot.tree.command(name="konkurs", description="Uruchom konkurs na kanale konkursowym")
@app_commands.describe(
    nagroda="Co jest do wygrania",
    czas_minuty="Czas trwania konkursu w minutach",
    wygrani="Wybierz ilu ma być wygranych"
)
@app_commands.choices(wygrani=[
    app_commands.Choice(name="1 wygrany", value=1),
    app_commands.Choice(name="2 wygranych", value=2),
    app_commands.Choice(name="3 wygranych", value=3),
    app_commands.Choice(name="4 wygranych", value=4),
    app_commands.Choice(name="5 wygranych", value=5),
])
@is_admin_staff()
async def konkurs(interaction: discord.Interaction, nagroda: str, czas_minuty: int, wygrani: app_commands.Choice[int]):
    wygrani_val = wygrani.value
    target = interaction.guild.get_channel(KONKURSY_CHANNEL_ID) or interaction.channel
    end_time = discord.utils.utcnow() + datetime.timedelta(minutes=czas_minuty)
    timestamp = int(end_time.timestamp())
    view = GiveawayView(nagroda, wygrani_val)
    embed = discord.Embed(title="🎉 KONKURS • ObsShop", description=f"🎁 **Nagroda:** {nagroda}\n⏱️ **Koniec:** <t:{timestamp}:R> (<t:{timestamp}:f>)", color=discord.Color.gold())
    embed.add_field(name="🏆 Liczba zwycięzców", value=str(wygrani_val), inline=True)
    embed.add_field(name="👥 Uczestnicy", value="0", inline=True)
    embed.add_field(name="👑 Organizator", value=interaction.user.mention, inline=True)
    embed.set_footer(text="Kliknij zielony przycisk poniżej, aby wziąć udział!")
    await interaction.response.send_message(f"✅ Konkurs wystartował na {target.mention}!", ephemeral=True)
    msg = await target.send(embed=embed, view=view)
    await asyncio.sleep(czas_minuty * 60)

    for item in view.children:
        item.disabled = True
        item.label = "Konkurs zakończony"
    if len(view.participants) == 0:
        end_embed = discord.Embed(
            title="🔴 KONKURS ZAKOŃCZONY • ObsShop",
            description=f"🎁 **Nagroda:** {nagroda}\n❌ **Wynik:** Brak uczestników w tym konkursie.",
            color=discord.Color.red()
        )
        end_embed.set_footer(text="ObsShop • Konkurs nieaktualny")
        await msg.edit(embed=end_embed, view=view)
        await target.send(f"🔴 **Konkurs o `{nagroda}` został zakończony!** Niestety nikt nie wziął udziału.")
    else:
        winners_ids = random.sample(list(view.participants), min(wygrani_val, len(view.participants)))
        winners_mentions = ", ".join(f"<@{uid}>" for uid in winners_ids)
        end_embed = discord.Embed(
            title="🔴 KONKURS ZAKOŃCZONY • ObsShop",
            description=f"🎁 **Nagroda:** {nagroda}\n🏆 **Zwycięzcy:** {winners_mentions}\n📩 **Aby odebrać nagrodę, otwórz ticket o kategorii `KONKURSY`!**",
            color=discord.Color.red()
        )
        end_embed.add_field(name="👥 Liczba uczestników", value=str(len(view.participants)), inline=True)
        end_embed.add_field(name="👑 Organizator", value=interaction.user.mention, inline=True)
        end_embed.set_footer(text="ObsShop • Konkurs zakończony")
        await msg.edit(embed=end_embed, view=view)
        await target.send(
            f"🎉 **KONKURS ZAKOŃCZONY!**\n"
            f"🏆 Gratulacje {winners_mentions}! Wygrywasz: **{nagroda}**!\n"
            f"📩 **Aby odebrać nagrodę, otwórz ticket o kategorii `KONKURSY`!**"
        )
 
last_drop_wins = {}
claimed_drop_msg_ids = set()

@bot.tree.command(name="drop", description="Spróbuj szczęścia i wylosuj nagrodę (co 2h)")
@app_commands.checks.cooldown(1, 7200.0, key=lambda i: i.user.id)
async def drop(interaction: discord.Interaction):
    if interaction.channel_id != DROP_CHANNEL_ID:
        interaction.command.reset_cooldown(interaction)
        return await interaction.response.send_message(f"Nieprawidłowy kanał! Użyj tej komendy na <#{DROP_CHANNEL_ID}>.")

    nagrody = [
        "5k LF do wydania w sklepie",
        "Promocja -5%",
        "Promocja -10%",
        "8k LF do wydania w sklepie",
        "Promocja -15%",
        "10k LF do wydania w sklepie",
        "Promocja -20%",
        "12k LF do wydania w sklepie",
        "Promocja -25%",
        "Promocja -30%",
        "15k LF do wydania w sklepie",
        "Promocja -35%",
        "Promocja -40%",
        "🎨 Własny kolor nicku",
        "🍀 Szczęściarz",
        "🏷️ Własna ranga",
        "⭐ VIP",
        "💎 Elita",
        "👑 Legenda Ana Shop",
    ]
    wagi = [30, 26, 20, 12, 8, 6, 4, 2.5, 1.5, 1.0, 0.5, 0.3, 0.2, 0.8, 0.6, 0.3, 0.25, 0.15, 0.05]
    
    if random.random() < 0.10:
        wygrana = random.choices(nagrody, weights=wagi, k=1)[0]
        last_drop_wins[interaction.user.id] = wygrana
        embed = discord.Embed(
            title="✅ Wygrana",
            description=(
                f"🥇 **Nagroda: {wygrana}**\n\n"
                f"{interaction.user.mention}\n"
                "Aby odebrać nagrodę otwórz ticket (**Unikalna ranga**, **Własna rola** lub **Kolor nicku**) 📩 i wyślij screena tej wiadomości 📬\n\n"
                "🎮 | **Komenda /drop**\n"
                "🎲 | Można używać co 2h"
            ),
            color=discord.Color.green()
        )
    else:
        embed = discord.Embed(
            title="[X] Przegrana",
            description="🎮 | **Komenda /drop**\n🎲 | Można używać co 2h",
            color=discord.Color.red()
        )
    embed.set_footer(text="ObsShop")
    await interaction.response.send_message(embed=embed)


@drop.error
async def drop_error(interaction: discord.Interaction, error: app_commands.AppCommandError):
    if isinstance(error, app_commands.CommandOnCooldown):
        sekundy = int(error.retry_after)
        await interaction.response.send_message(f"⏳ Komendy `/drop` możesz używać co 2h! Spróbuj za **{sekundy // 3600}h {(sekundy % 3600) // 60}m**.", ephemeral=True)

@bot.tree.command(name="invites", description="Sprawdza zaproszenia użytkownika (tylko na kanale #sprawdź-zaproszenia)")
@app_commands.describe(uzytkownik="Kogo zaproszenia sprawdzić")
async def invites(interaction: discord.Interaction, uzytkownik: discord.Member = None):
    if interaction.channel_id != INVITES_CHANNEL_ID:
        return await interaction.response.send_message(f"Nieprawidłowy kanał! Użyj tej komendy na <#{INVITES_CHANNEL_ID}>.")
    target = uzytkownik or interaction.user
    stats = get_stats(target.id)
    lacznie = max(0, stats["joins"] - stats["leaves"] + stats["bonus"])
    embed = discord.Embed(title=f"Zaproszenia użytkownika {target.name}", description=f"📥 **Dołączenia**\n{stats['joins']}\n\n📤 **Odejścia**\n{stats['leaves']}\n\n💩 **Fake**\n{stats['fake']}\n\n✨ **Bonusowe**\n{stats['bonus']}\n\n📨 **Łącznie**\n{lacznie}", color=discord.Color.dark_theme())
    embed.set_thumbnail(url=target.display_avatar.url)
    embed.set_footer(text="ObsShop • System zaproszeń")
    await interaction.response.send_message(embed=embed)

@bot.tree.command(name="invites-bonus", description="Dodaje lub odejmuje bonusowe zaproszenia")
@app_commands.describe(uzytkownik="Komu dodać", ilosc="Liczba zaproszeń")
@is_admin_staff()
async def invites_bonus(interaction: discord.Interaction, uzytkownik: discord.Member, ilosc: int):
    stats = get_stats(uzytkownik.id)
    stats["bonus"] += ilosc
    await interaction.response.send_message(f"✅ Zmieniono bonusowe zaproszenia dla {uzytkownik.mention} o **{ilosc}** (obecnie: **{stats['bonus']}**).", ephemeral=True)
# ================= REKLAMY SPRZEDAWCÓW, STATUS, PARTNERSTWO, PROPOZYCJE, RABAT =================

@bot.tree.command(name="reklama", description="Sprawdza, kto ze sprzedawców zapromował serwer w wybranym dniu")
@app_commands.describe(dzien="Wpisz datę DD.MM.RRRR (np. 23.12.2026) — zostaw puste dla dzisiejszego dnia")
@is_owner_or_deputy()
async def reklama(interaction: discord.Interaction, dzien: str = None):
    now_pl = discord.utils.utcnow() + datetime.timedelta(hours=1)
    target_date = dzien.strip() if dzien else now_pl.strftime("%d.%m.%Y")

    sellers = get_pure_sellers(interaction.guild)
    if not sellers:
        return await interaction.response.send_message("📊 Nie znaleziono żadnych zwykłych sprzedawców (bez rang administracyjnych).", ephemeral=True)

    day_record = daily_promos.get(target_date, {})
    promoted = []
    not_promoted = []

    for member in sellers:
        times = day_record.get(member.id, [])
        m_count = seller_minuses.get(member.id, 0)
        if times:
            times_txt = ", ".join(times)
            promoted.append(f"✅ {member.mention} — **{len(times)}x** (`{times_txt}`) | Minusy: `{m_count}/2`")
        else:
            not_promoted.append(f"❌ {member.mention} | Minusy: `{m_count}/2`")

    embed = discord.Embed(title=f"📣 Raport Reklam Sprzedawców • {target_date}", color=discord.Color.gold())
    embed.add_field(name=f"✅ Zapromowali serwer ({len(promoted)}):", value="\n".join(promoted) if promoted else "Nikt tego dnia nie zapromował.", inline=False)
    embed.add_field(name=f"❌ Nie zapromowali ({len(not_promoted)}):", value="\n".join(not_promoted) if not_promoted else "Wszyscy sprzedawcy zapromowali! 🎉", inline=False)
    embed.set_footer(text="ObsShop • Codzienne rozliczanie o 23:55 (2 minusy = lota)")
    await interaction.response.send_message(embed=embed)

@bot.tree.command(name="minus-reset", description="Zeruje minusy wybranemu sprzedawcy")
@app_commands.describe(sprzedawca="Wybierz sprzedawcę")
@is_owner_or_deputy()
async def minus_reset(interaction: discord.Interaction, sprzedawca: discord.Member):
    seller_minuses[sprzedawca.id] = 0
    await interaction.response.send_message(f"✅ Wyzerowano minusy dla {sprzedawca.mention} (obecnie `0/2`).", ephemeral=True)

@bot.tree.command(name="rozlicz-dzien", description="Ręcznie wysyła podsumowanie plusów/minusów za dzisiaj na #plusy-i-minusy")
@is_owner_or_deputy()
async def rozlicz_dzien(interaction: discord.Interaction):
    now_pl = discord.utils.utcnow() + datetime.timedelta(hours=1)
    date_str = now_pl.strftime("%d.%m.%Y")
    await run_daily_promo_settlement(interaction.guild, date_str)
    await interaction.response.send_message(f"✅ Wysłano podsumowanie za **{date_str}** na kanał <#{PLUS_MINUS_CHANNEL_ID}>!", ephemeral=True)

@bot.tree.command(name="rabat", description="Oblicza cenę po zniżce z /drop (tylko Właściciel i Zastępca)")
@app_commands.describe(cena="Cena podstawowa (np. 50000 lub 50k)", procent="Procent zniżki (np. 25)")
@is_owner_or_deputy()
async def rabat(interaction: discord.Interaction, cena: str, procent: app_commands.Range[int, 1, 95]):
    try:
        cena_liczba = int(cena.lower().replace(" ", "").replace("k", "000"))
    except ValueError:
        return await interaction.response.send_message("❌ Wpisz poprawną kwotę (np. `50000` lub `50k`)!", ephemeral=True)
    znizka = int(cena_liczba * (procent / 100))
    do_zaplaty = cena_liczba - znizka
    embed = discord.Embed(title=f"🏷️ Kalkulator Rabatu (-{procent}%) • ObsShop", color=discord.Color.green())
    embed.add_field(name="💰 Cena przed rabatem:", value=f"**{cena_liczba:,}** LF".replace(",", " "), inline=True)
    embed.add_field(name=f"🎁 Zniżka (-{procent}%):", value=f"-**{znizka:,}** LF".replace(",", " "), inline=True)
    embed.add_field(name="✅ Do zapłaty:", value=f"**{do_zaplaty:,}** LF".replace(",", " "), inline=False)
    await interaction.response.send_message(embed=embed)

@bot.tree.command(name="status-sklepu", description="Ustawia status pracy sklepu (tylko Właściciel i Zastępca)")
@app_commands.describe(stan="Wybierz status sklepu", notatka="Opcjonalny dopisek")
@app_commands.choices(stan=[
    app_commands.Choice(name="🟢 SKLEP OTWARTY", value="otwarty"),
    app_commands.Choice(name="🔴 SKLEP ZAMKNIĘTY", value="zamkniety"),
])
@is_owner_or_deputy()
async def status_sklepu(interaction: discord.Interaction, stan: str, notatka: str = None):
    if stan == "otwarty":
        embed = discord.Embed(title="🟢 OBS-SHOP JEST TERAZ OTWARTY!", description=notatka or "Sprzedawcy są online! Otwórz ticket w kategorii **Zakup**, aby szybko kupić itemy za kasę LF.", color=discord.Color.green())
    else:
        embed = discord.Embed(title="🔴 OBS-SHOP JEST TERAZ ZAMKNIĘTY", description=notatka or "Aktualnie mamy przerwę. Możesz otworzyć ticket — zrealizujemy Twoje zamówienie, gdy tylko wrócimy!", color=discord.Color.red())
    embed.set_footer(text=f"Zaktualizował: {interaction.user.name}")
    await interaction.channel.send(embed=embed)
    await interaction.response.send_message("✅ Zaktualizowano status sklepu!", ephemeral=True)

class ProposalButtonView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Wyślij propozycję", style=discord.ButtonStyle.success, emoji="💡", custom_id="obsshop_proposal_btn")
    async def open_proposal_modal(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(ProposalModal())


class ProposalModal(discord.ui.Modal, title="Wyślij propozycję dla ObsShop"):
    pomysl = discord.ui.TextInput(
        label="Twój pomysł (np. jakie farmy/sety dodać)",
        style=discord.TextStyle.paragraph,
        placeholder="Opisz dokładnie swoją propozycję dla sklepu lub serwera...",
        max_length=1500
    )

    async def on_submit(self, interaction: discord.Interaction):
        target = interaction.guild.get_channel(PROPOSALS_CHANNEL_ID) or interaction.channel
        embed = discord.Embed(
            title="💡 Nowa propozycja gracza!",
            description=self.pomysl.value,
            color=discord.Color.gold()
        )
        embed.set_author(name=interaction.user.name, icon_url=interaction.user.display_avatar.url)
        embed.set_footer(text="Zagłosuj reakcjami 👍 lub 👎 poniżej!")

        msg = await target.send(embed=embed)
        await msg.add_reaction("👍")
        await msg.add_reaction("👎")
        await interaction.response.send_message(f"✅ Twoja propozycja została opublikowana na {target.mention}!", ephemeral=True)

@bot.tree.command(name="propozycja", description="Zgłoś własny pomysł na rozwój sklepu lub serwera")
async def propozycja(interaction: discord.Interaction):
    await interaction.response.send_modal(ProposalModal())

@bot.tree.command(name="panel-propozycje", description="Wysyła instrukcję zgłaszania propozycji na #propozycje")
@is_admin_staff()
async def panel_propozycje(interaction: discord.Interaction):
    target = interaction.guild.get_channel(PROPOSALS_CHANNEL_ID) or interaction.channel
    embed = discord.Embed(
        title="💡 Propozycje • ObsShop",
        description=(
            "Masz pomysł, co możemy ulepszyć na naszym serwerze Discord lub jakich **farm, setów, itemów czy usług** brakuje w ofercie **ObsShop**? Podziel się nim z nami!\n\n"
            "**📋 Jak dodać własną propozycję?**\n"
            "**1.** Wpisz na czacie komendę **`/propozycja`** i wyślij.\n"
            "**2.** W okienku, które wyskoczy na ekranie, opisz dokładnie swój pomysł.\n"
            "**3.** Kliknij **Wyślij** — bot automatycznie opublikuje Twoją propozycję w ramce i doda głosowanie (**👍** / **👎**).\n\n"
            "**📌 Zasady:**\n"
            "• Pisz konkretnie i kulturalnie — nie składaj propozycji dla żartów.\n"
            "• Najlepsze propozycje z największą liczbą głosów **👍** wprowadzimy na serwer!"
        ),
        color=discord.Color.gold()
    )
    if interaction.guild.icon:
        embed.set_thumbnail(url=interaction.guild.icon.url)
    embed.set_footer(text="ObsShop • Tworzymy ten sklep razem z Wami!")
    await target.send(embed=embed, view=ProposalButtonView())
    await interaction.response.send_message(f"✅ Wysłano instrukcję propozycji na {target.mention}!", ephemeral=True)
    
class PartnershipModal(discord.ui.Modal, title="Dodaj reklamę partnerską"):
    reklama = discord.ui.TextInput(label="Treść reklamy serwera partnerskiego", style=discord.TextStyle.paragraph, placeholder="Wklej tutaj gotowy tekst reklamy...", max_length=2000)
    ping = discord.ui.TextInput(label="Oznaczyć @everyone? (wpisz: tak lub nie)", default="nie", max_length=5)
    async def on_submit(self, interaction: discord.Interaction):
        embed = discord.Embed(title="🤝 NOWE PARTNERSTWO • ObsShop", description=self.reklama.value, color=discord.Color.blurple())
        embed.set_footer(text=f"Partnerstwo zrealizował: {interaction.user.name}")
        content = "@everyone" if self.ping.value.lower() == "tak" else None
        await interaction.channel.send(content=content, embed=embed)
        await interaction.response.send_message("✅ Opublikowano partnerstwo!", ephemeral=True)

@bot.tree.command(name="partnerstwo", description="Publikuje reklamę partnerską (tylko Właściciel i Zastępca)")
@is_owner_or_deputy()
async def partnerstwo(interaction: discord.Interaction):
    await interaction.response.send_modal(PartnershipModal())
# ================= KOLOR NICKU, NAZWA TICKETU I MODERACJA =================

@bot.tree.command(name="nazwa-ticketu", description="Zmienia nazwę obecnego ticketu (tylko Właściciel i Zastępca)")
@app_commands.describe(nowa_nazwa="Nowa nazwa kanału ticketu")
@is_owner_or_deputy()
async def nazwa_ticketu(interaction: discord.Interaction, nowa_nazwa: str):
    if interaction.channel.category_id != TICKET_CATEGORY_ID:
        return await interaction.response.send_message("❌ Tej komendy używaj wyłącznie na kanale ticketu!", ephemeral=True)
    clean_name = nowa_nazwa.lower().strip().replace(" ", "-")
    await interaction.channel.edit(name=clean_name, reason=f"Zmiana nazwy ticketu przez {interaction.user}")
    await interaction.response.send_message(f"✅ Zmieniono nazwę ticketu na **`#{clean_name}`**!", ephemeral=True)

@bot.tree.command(name="kolor", description="Zmień kolor swojego nicku (Właściciel, Zastępca, Administrator)")
@app_commands.describe(wybor="Wybierz kolor", wlasny_hex="Opcjonalnie kod HEX (np. #ff0055)")
@app_commands.choices(wybor=[
    app_commands.Choice(name="🔴 Czerwony", value="#e74c3c"),
    app_commands.Choice(name="🔵 Niebieski", value="#3498db"),
    app_commands.Choice(name="🟢 Zielony", value="#2ecc71"),
    app_commands.Choice(name="🟡 Złoty / Żółty", value="#f1c40f"),
    app_commands.Choice(name="🟣 Fioletowy", value="#9b59b6"),
    app_commands.Choice(name="🩷 Różowy", value="#ff66b2"),
    app_commands.Choice(name="🟠 Pomarańczowy", value="#e67e22"),
    app_commands.Choice(name="⚪ Biały", value="#ffffff"),
    app_commands.Choice(name="⚫ Czarny", value="#111111"),
    app_commands.Choice(name="❌ Usuń kolor", value="usun"),
])
@is_admin_staff()
async def kolor(interaction: discord.Interaction, wybor: str, wlasny_hex: str = None):
    await interaction.response.defer(ephemeral=True)
    guild = interaction.guild
    member = interaction.user
    role_name = f"Kolor • {member.name}"
    existing_role = discord.utils.get(guild.roles, name=role_name)
    if wybor == "usun" and not wlasny_hex:
        if existing_role:
            await existing_role.delete(reason="Usunięcie koloru nicku")
            return await interaction.followup.send("🗑️ Usunięto Twój kolor nicku.", ephemeral=True)
        return await interaction.followup.send("Nie masz ustawionego koloru.", ephemeral=True)
    hex_code = (wlasny_hex or wybor).lstrip("#")
    try:
        color = discord.Color(int(hex_code, 16))
    except ValueError:
        return await interaction.followup.send("❌ Niepoprawny kod HEX! Podaj np. `#ff0055`.", ephemeral=True)
    try:
        if existing_role:
            await existing_role.edit(color=color, reason="Zmiana koloru nicku")
            role = existing_role
        else:
            role = await guild.create_role(name=role_name, color=color, reason="Ustawienie koloru nicku")
            if guild.me.top_role.position > 1:
                await role.edit(position=guild.me.top_role.position - 1)
        if role not in member.roles:
            await member.add_roles(role)
        await interaction.followup.send(embed=discord.Embed(title="🎨 Zmieniono kolor nicku!", description=f"Nowy kolor: **#{hex_code.upper()}**", color=color), ephemeral=True)
    except discord.Forbidden:
        await interaction.followup.send("❌ Bot potrzebuje uprawnienia **Zarządzanie rolami** oraz musi być wyżej na liście ról!", ephemeral=True)

@bot.tree.command(name="clear", description="Usuwa wiadomości z kanału")
@app_commands.describe(ilosc="Liczba wiadomości (1-100)")
@is_admin_staff()
async def clear(interaction: discord.Interaction, ilosc: app_commands.Range[int, 1, 100]):
    await interaction.response.defer(ephemeral=True)
    deleted = await interaction.channel.purge(limit=ilosc)
    await interaction.followup.send(f"🧹 Usunięto **{len(deleted)}** wiadomości.", ephemeral=True)

class MuteModal(discord.ui.Modal, title="Wycisz użytkownika (Mute)"):
    czas = discord.ui.TextInput(label="Czas w minutach (np. 10)", default="10", max_length=10)
    powod = discord.ui.TextInput(label="Powód wyciszenia", default="Nie podano powodu", required=False, max_length=300)
    def __init__(self, target: discord.Member):
        super().__init__()
        self.target = target
    async def on_submit(self, interaction: discord.Interaction):
        try:
            minuty = int(self.czas.value)
        except ValueError:
            return await interaction.response.send_message("❌ Podaj poprawną liczbę minut!", ephemeral=True)
        powod_txt = self.powod.value or "Nie podano powodu"
        await self.target.timeout(datetime.timedelta(minutes=minuty), reason=powod_txt)
        embed = discord.Embed(title="🔇 Użytkownik został wyciszony!", description=f"👤 **Użytkownik:** {self.target.mention}\n⏱️ **Czas:** {minuty} minut\n📝 **Powód:** {powod_txt}\n🛡️ **Moderator:** {interaction.user.mention}", color=discord.Color.orange())
        await interaction.response.send_message(embed=embed)

@bot.tree.command(name="mute", description="Wycisza użytkownika (formularz jak /sklep)")
@app_commands.describe(uzytkownik="Wybierz użytkownika")
@is_admin_staff()
async def mute(interaction: discord.Interaction, uzytkownik: discord.Member):
    await interaction.response.send_modal(MuteModal(uzytkownik))

@bot.tree.command(name="unmute", description="Zdejmuje wyciszenie z użytkownika")
@app_commands.describe(uzytkownik="Wybierz użytkownika", powod="Powód")
@is_admin_staff()
async def unmute(interaction: discord.Interaction, uzytkownik: discord.Member, powod: str = "Nie podano powodu"):
    await uzytkownik.timeout(None, reason=powod)
    embed = discord.Embed(title="🔊 Wyciszenie zostało zdjęte!", description=f"👤 **Użytkownik:** {uzytkownik.mention}\n📝 **Powód:** {powod}\n🛡️ **Moderator:** {interaction.user.mention}", color=discord.Color.green())
    await interaction.response.send_message(embed=embed)

class KickModal(discord.ui.Modal, title="Wyrzuć użytkownika (Kick)"):
    powod = discord.ui.TextInput(label="Powód wyrzucenia", style=discord.TextStyle.paragraph, default="Brak podanego powodu", required=False, max_length=300)
    def __init__(self, target: discord.Member):
        super().__init__()
        self.target = target
    async def on_submit(self, interaction: discord.Interaction):
        powod_txt = self.powod.value or "Brak podanego powodu"
        await self.target.kick(reason=powod_txt)
        embed = discord.Embed(title="👢 Użytkownik został wyrzucony!", description=f"👤 **Użytkownik:** {self.target.mention}\n📝 **Powód:** {powod_txt}\n🛡️ **Moderator:** {interaction.user.mention}", color=discord.Color.orange())
        await interaction.response.send_message(embed=embed)

@bot.tree.command(name="kick", description="Wyrzuca użytkownika (formularz jak /sklep)")
@app_commands.describe(uzytkownik="Wybierz użytkownika")
@is_admin_staff()
async def kick(interaction: discord.Interaction, uzytkownik: discord.Member):
    await interaction.response.send_modal(KickModal(uzytkownik))

class BanModal(discord.ui.Modal, title="Zbanuj użytkownika (Ban)"):
    powod = discord.ui.TextInput(label="Powód bana", style=discord.TextStyle.paragraph, default="Brak podanego powodu", required=False, max_length=300)
    def __init__(self, target: discord.Member):
        super().__init__()
        self.target = target
    async def on_submit(self, interaction: discord.Interaction):
        powod_txt = self.powod.value or "Brak podanego powodu"
        await self.target.ban(reason=powod_txt)
        embed = discord.Embed(title="🔨 Użytkownik został zbanowany!", description=f"👤 **Użytkownik:** {self.target.mention}\n📝 **Powód:** {powod_txt}\n🛡️ **Moderator:** {interaction.user.mention}", color=discord.Color.red())
        await interaction.response.send_message(embed=embed)

@bot.tree.command(name="ban", description="Banuje użytkownika (formularz jak /sklep)")
@app_commands.describe(uzytkownik="Wybierz użytkownika")
@is_admin_staff()
async def ban(interaction: discord.Interaction, uzytkownik: discord.Member):
    await interaction.response.send_modal(BanModal(uzytkownik))

class UnbanModal(discord.ui.Modal, title="Odbanuj użytkownika (Unban)"):
    user_id = discord.ui.TextInput(label="ID zbanowanego użytkownika", placeholder="np. 123456789012345678", max_length=30)
    powod = discord.ui.TextInput(label="Powód odbanowania", default="Brak podanego powodu", required=False, max_length=300)
    async def on_submit(self, interaction: discord.Interaction):
        powod_txt = self.powod.value or "Brak podanego powodu"
        try:
            user = await bot.fetch_user(int(self.user_id.value.strip()))
            await interaction.guild.unban(user, reason=powod_txt)
            embed = discord.Embed(title="✅ Użytkownik został odbanowany!", description=f"👤 **Użytkownik:** **{user}** (`{user.id}`)\n📝 **Powód:** {powod_txt}\n🛡️ **Moderator:** {interaction.user.mention}", color=discord.Color.green())
            await interaction.response.send_message(embed=embed)
        except ValueError:
            await interaction.response.send_message("❌ Podaj poprawne liczbowe ID użytkownika!", ephemeral=True)
        except discord.NotFound:
            await interaction.response.send_message("❌ Ten użytkownik nie znajduje się na liście zbanowanych.", ephemeral=True)

@bot.tree.command(name="unban", description="Odbanowuje użytkownika (formularz jak /sklep)")
@is_admin_staff()
async def unban(interaction: discord.Interaction):
    await interaction.response.send_modal(UnbanModal())
    
@bot.tree.command(name="urlop", description="Zgłoś swój urlop jako Sprzedawca / członek ekipy ObsShop")
@app_commands.describe(od_kiedy="Data rozpoczęcia (np. 26.12)", do_kiedy="Data powrotu (np. 30.12)", powod="Powód nieobecności")
async def urlop_cmd(interaction: discord.Interaction, od_kiedy: str, do_kiedy: str, powod: str):
    user_role_ids = [r.id for r in interaction.user.roles]
    if not any(r_id in user_role_ids for r_id in STAFF_ROLE_IDS) and not interaction.user.guild_permissions.administrator:
        return await interaction.response.send_message("❌ Komenda `/urlop` jest dostępna tylko dla **Sprzedawców i Administracji ObsShop**!", ephemeral=True)

    target_ch = interaction.guild.get_channel(URLOPY_CHANNEL_ID) or interaction.channel
    embed = discord.Embed(
        title="🏖️ Zgłoszenie Urlopu • ObsShop",
        color=discord.Color.gold()
    )
    embed.add_field(name="👤 Członek ekipy", value=interaction.user.mention, inline=False)
    embed.add_field(name="📅 Od kiedy", value=od_kiedy, inline=True)
    embed.add_field(name="📅 Do kiedy", value=do_kiedy, inline=True)
    embed.add_field(name="📝 Powód", value=powod, inline=False)
    embed.set_footer(text="ObsShop • Urlopy")

    await target_ch.send(embed=embed)
    await interaction.response.send_message(f"✅ Twój urlop został zapisany na kanale {target_ch.mention}!", ephemeral=True)

@bot.tree.command(name="awans", description="Nadaj awans członkowi ekipy i ogłoś to na kanale")
@app_commands.describe(uzytkownik="Osoba otrzymująca awans", nowa_ranga="Nowa rola dla użytkownika", powod="Powód awansu")
@is_owner_or_deputy()
async def awans_cmd(interaction: discord.Interaction, uzytkownik: discord.Member, nowa_ranga: discord.Role, powod: str):
    try:
        await uzytkownik.add_roles(nowa_ranga, reason=f"Awans nadany przez {interaction.user}")
    except discord.Forbidden:
        return await interaction.response.send_message("❌ Przesuń rolę bota `Admin ObsShop` wyżej niż nadawaną rangę!", ephemeral=True)

    target_ch = interaction.guild.get_channel(AWANSE_CHANNEL_ID) or interaction.channel
    embed = discord.Embed(
        title="📈 AWANS W EKIPIE • ObsShop",
        description=f"Gratulacje dla {uzytkownik.mention}!",
        color=discord.Color.green()
    )
    embed.add_field(name="🏅 Nowa ranga", value=nowa_ranga.mention, inline=True)
    embed.add_field(name="👮 Nadany przez", value=interaction.user.mention, inline=True)
    embed.add_field(name="📝 Powód", value=powod, inline=False)
    embed.set_footer(text="ObsShop • Awanse i Degrady")

    await target_ch.send(content=uzytkownik.mention, embed=embed)
    await interaction.response.send_message(f"✅ Pomyślnie awansowano {uzytkownik.mention} na {nowa_ranga.mention}!", ephemeral=True)

@bot.tree.command(name="degrad", description="Zdegraduj członka ekipy (odbierz rangę i ogłoś na kanale)")
@app_commands.describe(uzytkownik="Osoba do degradacji", odbierana_ranga="Ranga do zabrania", powod="Powód degradacji")
@is_owner_or_deputy()
async def degrad_cmd(interaction: discord.Interaction, uzytkownik: discord.Member, odbierana_ranga: discord.Role, powod: str):
    try:
        await uzytkownik.remove_roles(odbierana_ranga, reason=f"Degrad nadany przez {interaction.user}")
    except discord.Forbidden:
        return await interaction.response.send_message("❌ Przesuń rolę bota `Admin ObsShop` wyżej niż odbieraną rangę!", ephemeral=True)

    target_ch = interaction.guild.get_channel(AWANSE_CHANNEL_ID) or interaction.channel
    embed = discord.Embed(
        title="📉 DEGRADACJA W EKIPIE • ObsShop",
        description=f"Użytkownik {uzytkownik.mention} został zdegradowany.",
        color=discord.Color.red()
    )
    embed.add_field(name="🔻 Odebrana ranga", value=odbierana_ranga.mention, inline=True)
    embed.add_field(name="👮 Nadany przez", value=interaction.user.mention, inline=True)
    embed.add_field(name="📝 Powód", value=powod, inline=False)
    embed.set_footer(text="ObsShop • Awanse i Degrady")

    await target_ch.send(content=uzytkownik.mention, embed=embed)
    await interaction.response.send_message(f"✅ Zdegradowano {uzytkownik.mention} (odebrano {odbierana_ranga.mention}).", ephemeral=True)
    
REGULAMIN_CHANNEL_ID = 1579578986957381844
WERYFIKACJA_CHANNEL_ID = 1579515820957106189
CENNIK_CHANNEL_ID = 1579615781212389396

from io import BytesIO
from PIL import Image, ImageDraw, ImageFont

def create_welcome_card(avatar_bytes: bytes, username: str, member_count: int) -> BytesIO:
    width, height = 820, 260
    bg = Image.new("RGBA", (width, height), (14, 15, 24, 255))
    draw = ImageDraw.Draw(bg)

    for x in range(width):
        r = int(16 + (x / width) * 28)
        g = int(17 + (x / width) * 14)
        b = int(32 + (x / width) * 46)
        draw.line([(x, 0), (x, height)], fill=(r, g, b, 255))

    draw.rectangle([0, 0, 8, height], fill=(241, 196, 15, 255))
    draw.rectangle([0, 0, width - 1, height - 1], outline=(138, 92, 246, 180), width=3)

    avatar_size = 154
    avatar = Image.open(BytesIO(avatar_bytes)).convert("RGBA").resize((avatar_size, avatar_size))
    mask = Image.new("L", (avatar_size, avatar_size), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, avatar_size, avatar_size), fill=255)

    draw.ellipse([43, 47, 43 + avatar_size + 12, 47 + avatar_size + 12], fill=(241, 196, 15, 255))
    bg.paste(avatar, (49, 53), mask)

    try:
        font_badge = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 18)
        font_small = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 22)
        font_big = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 42)
        font_sub = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 23)
    except Exception:
        font_badge = ImageFont.load_default()
        font_small = ImageFont.load_default()
        font_big = ImageFont.load_default()
        font_sub = ImageFont.load_default()

    draw.rounded_rectangle([620, 22, 790, 56], radius=10, fill=(241, 196, 15, 255))
    draw.text((648, 29), "OBSSHOP", fill=(18, 18, 24, 255), font=font_badge)

    draw.text((238, 60), "Dołączyłeś do oficjalnego sklepu!", fill=(185, 190, 215, 255), font=font_small)
    draw.text((238, 95), username[:18], fill=(255, 255, 255, 255), font=font_big)
    draw.text((238, 158), f"Klient nr #{member_count} na serwerze", fill=(241, 196, 15, 255), font=font_sub)

    out = BytesIO()
    bg.save(out, format="PNG")
    out.seek(0)
    return out

@bot.event
async def on_member_join(member: discord.Member):
    if member.bot:
        return

    avatar_bytes = await member.display_avatar.read()
    card_file = await asyncio.to_thread(
        create_welcome_card,
        avatar_bytes,
        member.display_name,
        member.guild.member_count
    )
    discord_file = discord.File(fp=card_file, filename="welcome.png")

    embed = discord.Embed(
        title="🛒 Witamy w ObsShop!",
        description=(
            f"Siema {member.mention}! Cieszymy się, że wpadłeś na nasz serwer.\n\n"
            f"📌 **Jak zacząć krok po kroku?**\n"
            f"• Przeczytaj zasady panujące w sklepie na kanale <#{REGULAMIN_CHANNEL_ID}>\n"
            f"• Odblokuj pełny dostęp do kanałów klikając na <#{WERYFIKACJA_CHANNEL_ID}>\n"
            f"• Sprawdź naszą aktualną ofertę na <#{CENNIK_CHANNEL_ID}>"
        ),
        color=discord.Color.purple()
    )
    embed.set_image(url="attachment://welcome.png")
    embed.set_footer(text="ObsShop • Bezpieczne i szybkie zakupy")

    try:
        await member.send(embed=embed, file=discord_file)
    except discord.Forbidden:
        pass
    await update_all_counters(member.guild)
@bot.listen("on_ready")
async def start_counters_and_konkurs():
    bot.add_view(ClosedTicketManageView())
        for g in bot.guilds:
        await update_all_counters(g)

def parse_duration_seconds(text: str) -> int:
    text = text.strip().lower()
    total = 0
    for num, unit in re.findall(r"(\d+)\s*(mo|mies|w|d|h|m|s)", text):
        n = int(num)
        if unit in ("mo", "mies"):
            total += n * 2592000
        elif unit == "w":
            total += n * 604800
        elif unit == "d":
            total += n * 86400
        elif unit == "h":
            total += n * 3600
        elif unit == "m":
            total += n * 60
        elif unit == "s":
            total += n
    if total == 0 and text.isdigit():
        total = int(text) * 86400
    return total

def build_konkurs_sprz_embed(data: dict) -> discord.Embed:
    active = data.get("active", False)
    prize = data.get("prize", "Nagroda niespodzianka")
    end_ts = data.get("end_ts", 0)
    scores = data.get("scores", {})

    ranked = []
    for uid, st in scores.items():
        t_cnt = st.get("tickets", 0)
        l_cnt = st.get("legits", 0)
        pts = t_cnt + l_cnt
        if pts > 0:
            ranked.append((uid, pts, t_cnt, l_cnt))
    ranked.sort(key=lambda x: (x[1], x[2], x[3]), reverse=True)

    if active and end_ts > 0 and int(time.time()) >= end_ts:
        active = False
    status_line = f"🟢 **AKTYWNY** • Koniec: <t:{end_ts}:R> (<t:{end_ts}:f>)" if active else f"🔴 **NIEAKTUALNY (Zakończony)** • Zakończono: <t:{end_ts}:f>"
    lines = [
        f"🎁 **Nagroda:** {prize}",
        f"⏱️ **Status:** {status_line}",
        "📌 *Zlicza odebrane tickety + potwierdzone legit checki wyłącznie dla roli <@&1579573517521911860>.*",
        "",
        "### 🏆 Aktualny Ranking Sprzedawców:"
    ]

    if not ranked:
        lines.append("> *Brak jeszcze punktów — odbierz ticket lub zbierz legit checka!*")
    else:
        medals = ["🥇", "🥈", "🥉"]
        for idx, (uid, pts, t_cnt, l_cnt) in enumerate(ranked[:15]):
            prefix = medals[idx] if idx < 3 else f"**{idx + 1}.**"
            lines.append(f"{prefix} <@{uid}> — **{pts} pkt** (`🙋 {t_cnt}` ticketów | `✅ {l_cnt}` legitów)")

    embed = discord.Embed(
        title="🏆 KONKURS SPRZEDAWCÓW • ObsShop",
        description="\n".join(lines),
        color=discord.Color.gold() if active else discord.Color.dark_grey()
    )
    embed.set_footer(text="ObsShop • Tablica aktualizowana automatycznie na żywo")
    return embed

async def refresh_konkurs_sprz_board(guild: discord.Guild):
    if not guild or not RANKING_SPRZEDAWCOW_CHANNEL_ID:
        return
    ch = guild.get_channel(RANKING_SPRZEDAWCOW_CHANNEL_ID)
    if not ch:
        return
    data = load_konkurs_sprz()
    msg_id = data.get("message_id")
    embed = build_konkurs_sprz_embed(data)
    if msg_id:
        try:
            msg = await ch.fetch_message(msg_id)
            await msg.edit(embed=embed)
            return
        except Exception:
            pass
    sent = await ch.send(embed=embed)
    data["message_id"] = sent.id
    save_konkurs_sprz(data)

async def finish_konkurs_sprz(guild: discord.Guild):
    data = load_konkurs_sprz()
    if not data.get("active"):
        return
    data["active"] = False
    save_konkurs_sprz(data)
    await refresh_konkurs_sprz_board(guild)

    ch = guild.get_channel(RANKING_SPRZEDAWCOW_CHANNEL_ID)
    scores = data.get("scores", {})
    winners_count = max(1, min(3, int(data.get("winners_count", 1))))
    prizes = [
        data.get("prize_1") or data.get("prize", "Nagroda 1. miejsca"),
        data.get("prize_2") or "Brak",
        data.get("prize_3") or "Brak"
    ]
    ranked = sorted(
        [(uid, st.get("tickets", 0) + st.get("legits", 0)) for uid, st in scores.items() if (st.get("tickets", 0) + st.get("legits", 0)) > 0],
        key=lambda x: x[1],
        reverse=True
    )
    if not ranked:
        if ch:
            await ch.send("🔴 **KONKURS SPRZEDAWCÓW NIEAKTUALNY (Zakończony)!** W tym okresie żaden sprzedawca nie zdobył punktów.")
        return

    top_winners = ranked[:winners_count]
    medals = ["🥇 1. miejsce", "🥈 2. miejsce", "🥉 3. miejsce"]
    winners_lines = []
    for idx, (uid, pts) in enumerate(top_winners):
        p_txt = prizes[idx] if idx < len(prizes) and prizes[idx] != "Brak" else prizes[0]
        winners_lines.append(f"{medals[idx]}: <@{uid}> (**{pts} pkt**) → 🎁 **{p_txt}**")

    win_text = (
        f"🎉 **KONKURS SPRZEDAWCÓW ZAKOŃCZONY!**\n\n"
        + "\n".join(winners_lines)
        + f"\n\n📩 **Aby odebrać swoją nagrodę, otwórz ticket o kategorii `KONKURSY`!**"
    )
    if ch:
        await ch.send(win_text)

async def run_konkurs_sprz_timer(guild: discord.Guild, secs: int):
    await asyncio.sleep(secs)
    await finish_konkurs_sprz(guild)

async def konkurs_sprz_watcher():
    while True:
        await asyncio.sleep(10)
        try:
            data = load_konkurs_sprz()
            if data.get("active") and data.get("end_ts", 0) > 0:
async def finish_konkurs_sprz(guild: discord.Guild):
    data = load_konkurs_sprz()
    if not data.get("active"):
        return
    data["active"] = False
    save_konkurs_sprz(data)
    await refresh_konkurs_sprz_board(guild)

    ch = guild.get_channel(RANKING_SPRZEDAWCOW_CHANNEL_ID)
    scores = data.get("scores", {})
    winners_count = max(1, min(3, int(data.get("winners_count", 1))))
    prizes = [
        data.get("prize_1") or data.get("prize", "Nagroda 1. miejsca"),
        data.get("prize_2") or "Brak",
        data.get("prize_3") or "Brak"
    ]
    ranked = sorted(
        [(uid, st.get("tickets", 0) + st.get("legits", 0)) for uid, st in scores.items() if (st.get("tickets", 0) + st.get("legits", 0)) > 0],
        key=lambda x: x[1],
        reverse=True
    )
    if not ranked:
        if ch:
            await ch.send("🔴 **KONKURS SPRZEDAWCÓW NIEAKTUALNY (Zakończony)!** W tym okresie żaden sprzedawca nie zdobył punktów.")
        return

    top_winners = ranked[:winners_count]
    medals = ["🥇 1. miejsce", "🥈 2. miejsce", "🥉 3. miejsce"]
    winners_lines = []
    for idx, (uid, pts) in enumerate(top_winners):
        p_txt = prizes[idx] if idx < len(prizes) and prizes[idx] != "Brak" else prizes[0]
        winners_lines.append(f"{medals[idx]}: <@{uid}> (**{pts} pkt**) → 🎁 **{p_txt}**")

    win_text = (
        f"🎉 **KONKURS SPRZEDAWCÓW ZAKOŃCZONY!**\n\n"
        + "\n".join(winners_lines)
        + f"\n\n📩 **Aby odebrać swoją nagrodę, otwórz ticket o kategorii `KONKURSY`!**"
    )
    if ch:
        await ch.send(win_text)

@bot.tree.command(name="konkurs_sprzedawcow", description="Uruchom konkurs na żywo dla sprzedawców (tylko Właściciel)")
@app_commands.describe(
    czas="Czas trwania np. 1mo, 7d, 24h, 30m",
    wygrani="Wybierz ilu ma być wygranych",
    nagroda_1="Nagroda za 1. miejsce (największa)",
    nagroda_2="Nagroda za 2. miejsce (mniejsza - opcjonalnie)",
    nagroda_3="Nagroda za 3. miejsce (najmniejsza - opcjonalnie)"
)
@app_commands.choices(wygrani=[
    app_commands.Choice(name="1 wygrany", value=1),
    app_commands.Choice(name="2 wygranych", value=2),
    app_commands.Choice(name="3 wygranych", value=3),
])
async def konkurs_sprzedawcow_cmd(
    interaction: discord.Interaction,
    czas: str,
    wygrani: app_commands.Choice[int],
    nagroda_1: str,
    nagroda_2: str = "Brak",
    nagroda_3: str = "Brak"
):
    user_roles = [r.id for r in interaction.user.roles]
    if WLASCICIEL_ROLE_ID not in user_roles and interaction.user.id != interaction.guild.owner_id:
        return await interaction.response.send_message("❌ Tylko **Właściciel** może uruchomić konkurs sprzedawców!", ephemeral=True)

    await interaction.response.defer(ephemeral=True)

    secs = parse_duration_seconds(czas)
    if secs < 10:
        return await interaction.followup.send("❌ Podaj poprawny czas (np. `1mo`, `7d`, `24h`, `30m`).", ephemeral=True)

    end_ts = int(time.time()) + secs
    prize_summary = f"🥇 {nagroda_1}"
    if wygrani.value >= 2 and nagroda_2 != "Brak":
        prize_summary += f" | 🥈 {nagroda_2}"
    if wygrani.value >= 3 and nagroda_3 != "Brak":
        prize_summary += f" | 🥉 {nagroda_3}"

    data = {
        "active": True,
        "end_ts": end_ts,
        "prize": prize_summary,

async def finish_konkurs_sprz(guild: discord.Guild):
    data = load_konkurs_sprz()
    if not data.get("active"):
        return
    data["active"] = False
    save_konkurs_sprz(data)
    await refresh_konkurs_sprz_board(guild)

    ch = guild.get_channel(RANKING_SPRZEDAWCOW_CHANNEL_ID)
    scores = data.get("scores", {})
    winners_count = max(1, min(3, int(data.get("winners_count", 1))))
    prizes = [
        data.get("prize_1") or data.get("prize", "Nagroda 1. miejsca"),
        data.get("prize_2") or "Brak",
        data.get("prize_3") or "Brak"
    ]
    ranked = sorted(
        [(uid, st.get("tickets", 0) + st.get("legits", 0)) for uid, st in scores.items() if (st.get("tickets", 0) + st.get("legits", 0)) > 0],
        key=lambda x: x[1],
        reverse=True
    )
    if not ranked:
        if ch:
            await ch.send("🔴 **KONKURS SPRZEDAWCÓW NIEAKTUALNY (Zakończony)!** W tym okresie żaden sprzedawca nie zdobył punktów.")
        return

    top_winners = ranked[:winners_count]
    medals = ["🥇 1. miejsce", "🥈 2. miejsce", "🥉 3. miejsce"]
    winners_lines = []
    for idx, (uid, pts) in enumerate(top_winners):
        p_txt = prizes[idx] if idx < len(prizes) and prizes[idx] != "Brak" else prizes[0]
        winners_lines.append(f"{medals[idx]}: <@{uid}> (**{pts} pkt**) → 🎁 **{p_txt}**")

    win_text = (
        f"🎉 **KONKURS SPRZEDAWCÓW ZAKOŃCZONY!**\n\n"
        + "\n".join(winners_lines)
        + f"\n\n📩 **Aby odebrać swoją nagrodę, otwórz ticket o kategorii `KONKURSY`!**"
    )
    if ch:
        await ch.send(win_text)

@bot.tree.command(name="konkurs_sprzedawcow", description="Uruchom konkurs na żywo dla sprzedawców (tylko Właściciel)")
@app_commands.describe(
    czas="Czas trwania np. 1mo, 7d, 24h, 30m",
    wygrani="Wybierz ilu ma być wygranych",
    nagroda_1="Nagroda za 1. miejsce (największa)",
    nagroda_2="Nagroda za 2. miejsce (mniejsza - opcjonalnie)",
    nagroda_3="Nagroda za 3. miejsce (najmniejsza - opcjonalnie)"
)
@app_commands.choices(wygrani=[
    app_commands.Choice(name="1 wygrany", value=1),
    app_commands.Choice(name="2 wygranych", value=2),
    app_commands.Choice(name="3 wygranych", value=3),
])
async def konkurs_sprzedawcow_cmd(
    interaction: discord.Interaction,
    czas: str,
    wygrani: app_commands.Choice[int],
    nagroda_1: str,
    nagroda_2: str = "Brak",
    nagroda_3: str = "Brak"
):
    user_roles = [r.id for r in interaction.user.roles]
    if WLASCICIEL_ROLE_ID not in user_roles and interaction.user.id != interaction.guild.owner_id:
        return await interaction.response.send_message("❌ Tylko **Właściciel** może uruchomić konkurs sprzedawców!", ephemeral=True)

    await interaction.response.defer(ephemeral=True)

    secs = parse_duration_seconds(czas)
    if secs < 10:
        return await interaction.followup.send("❌ Podaj poprawny czas (np. `1mo`, `7d`, `24h`, `30m`).", ephemeral=True)

    end_ts = int(time.time()) + secs
    prize_summary = f"🥇 {nagroda_1}"
    if wygrani.value >= 2 and nagroda_2 != "Brak":
        prize_summary += f" | 🥈 {nagroda_2}"
    if wygrani.value >= 3 and nagroda_3 != "Brak":
        prize_summary += f" | 🥉 {nagroda_3}"

    data = {
        "active": True,
        "end_ts": end_ts,
        "prize": prize_summary,
        "prize_1": nagroda_1,
        "prize_2": nagroda_2,
        "prize_3": nagroda_3,
        "winners_count": wygrani.value,
        "message_id": None,
        "scores": {}
    }
    save_konkurs_sprz(data)
    await refresh_konkurs_sprz_board(interaction.guild)
    await interaction.followup.send(f"✅ Konkurs sprzedawców wystartował na kanale <#{RANKING_SPRZEDAWCOW_CHANNEL_ID}>!", ephemeral=True)

    await asyncio.sleep(secs)
    await finish_konkurs_sprz(interaction.guild)

async def update_all_counters(guild: discord.Guild):
    if not guild:
        return
    await update_opinie_counter(guild)
    osoby_ch = guild.get_channel(OSOBY_COUNTER_CHANNEL_ID)
    if osoby_ch:
        try:
            await osoby_ch.edit(name=f"👥・Osoby: {guild.member_count}")
        except Exception:
            pass
    legity_ch = guild.get_channel(LEGITY_COUNTER_CHANNEL_ID)
    src_legit = guild.get_channel(LEGIT_CHANNEL_ID)
    if legity_ch and src_legit:
        cnt = 0
        async for m in src_legit.history(limit=1000):
            if not m.author.bot or m.embeds or m.attachments:
                cnt += 1
        try:
            await legity_ch.edit(name=f"✅・Legity: {cnt}")
        except Exception:
            pass

@bot.event
async def on_member_remove(member: discord.Member):
    await update_all_counters(member.guild)

@bot.event
async def on_message_delete(message: discord.Message):
    if not message.guild:
        return
    if message.channel.id in (OPINIE_CHANNEL_ID, LEGIT_CHANNEL_ID):
        await update_all_counters(message.guild)

@bot.listen("on_message")
async def track_legits_and_counters(message: discord.Message):
    if not message.guild or message.author.bot:
        return
    if message.channel.id == LEGIT_CHANNEL_ID:
        await update_all_counters(message.guild)
        for mentioned in message.mentions:
            if add_sprzedawca_point(mentioned, legits_delta=1):
                await refresh_konkurs_sprz_board(message.guild)

app = Flask("")

@app.route("/")
def home():
    return "ObsShop Bot dziala 24/7!"

def run_web():
    port = int(os.environ.get("PORT", 8080))
    app.run(host="0.0.0.0", port=port)

Thread(target=run_web, daemon=True).start()
bot.run(TOKEN)

