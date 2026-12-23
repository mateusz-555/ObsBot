import random
import os
import asyncio
import datetime
from threading import Thread
from flask import Flask
import discord
from discord import app_commands
from discord.ext import commands

# ================= KONFIGURACJA KANAŁÓW I RÓL =================
TOKEN = os.environ.get("TOKEN")
VERIFY_ROLE_ID = 1579781423030861894        # Zweryfikowany
WELCOME_CHANNEL_ID = 1579515820957106188     # #👋・powitania
DROP_CHANNEL_ID = 1579839099223670834        # #🎉・dropy
COMMANDS_CHANNEL_ID = 1580294198870151219    # #⚙️・komendy
GIVEAWAY_CHANNEL_ID = 1579839224461398046    # #🎁・konkursy
INVITES_CHANNEL_ID = 1579839191859077170     # #📨・sprawdz-zaproszenia
SCAMERS_CHANNEL_ID = 1580286363045994606     # #🚫・scamerzy
HOWTOBUY_CHANNEL_ID = 1580293524136534166    # #🛒・jak-kupic
PROMO_CHANNEL_ID = 1580286395766022214       # #💛・przeceny
AUTOROLE_CHANNEL_ID = 1579623771415781516    # #🔔・auto-role
SHOP_CHANNEL_ID = 1579615781212389396        # #💰・cennik
MARKET_CHANNEL_ID = 1585071772125106260      # #🛒・sprzedam-kupie
LEGIT_CHANNEL_ID = 0
SALES_LOG_CHANNEL_ID = 0

STAFF_ROLE_IDS = [
    1579516869482774528,  # Właściciel
    1579567875310751954,  # Zastępca
    1579613251413479516,  # Administrator
    1579573517521911860,  # Sprzedawca
]
ADMIN_ROLE_IDS = [
    1579516869482774528,  # Właściciel
    1579567875310751954,  # Zastępca
    1579613251413479516,  # Administrator
]
# ==============================================================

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

def get_stats(user_id: int):
    if user_id not in user_invite_stats:
        user_invite_stats[user_id] = {"joins": 0, "leaves": 0, "fake": 0, "bonus": 0}
    return user_invite_stats[user_id]

async def get_or_create_role(guild: discord.Guild, role_name: str) -> discord.Role:
    for r in guild.roles:
        if role_name.lower() in r.name.lower():
            return r
    return await guild.create_role(name=f"Powiadomienia: {role_name}", reason="Auto-rola ObsShop")

class CloseTicketView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Zamknij ticket", style=discord.ButtonStyle.danger, emoji="🔒", custom_id="close_ticket_btn")
    async def close_ticket(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_message("🔒 Zamykanie ticketu...", ephemeral=True)
        await interaction.channel.delete(reason=f"Ticket zamknięty przez {interaction.user}")

class TicketSelect(discord.ui.Select):
    def __init__(self):
        options = [
            discord.SelectOption(label="Zakup", value="zakup", emoji="🛒", description="Kupno itemów / usług za kasę LF"),
            discord.SelectOption(label="Sprzedaż", value="sprzedaz", emoji="💰", description="Sprzedaż itemów / kasy LF dla ObsShop"),
            discord.SelectOption(label="Pomoc", value="pomoc", emoji="🛠️", description="Pomoc z wymianą lub pytanie do administracji"),
            discord.SelectOption(label="Inne", value="inne", emoji="📩", description="Współpraca lub inna sprawa"),
        ]
        super().__init__(placeholder="Wybierz temat ticketu", min_values=1, max_values=1, options=options, custom_id="obsshop_ticket_select")

    async def callback(self, interaction: discord.Interaction):
        choice = self.values[0]
        guild = interaction.guild
        channel_name = f"{choice}-{interaction.user.name}".lower().replace(" ", "-")
        existing = discord.utils.get(guild.text_channels, name=channel_name)
        if existing:
            return await interaction.response.send_message(f"❌ Masz już otwarty taki ticket: {existing.mention}", ephemeral=True)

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
            "zakup": ("🛒 Ticket: ZAKUP (Anarchia LF)", f"Witaj {interaction.user.mention}!\n\n**Notatka przed zakupem:**\n• Napisz, **co dokładnie chcesz kupić**.\n• Podaj **ile kasy LF** oferujesz.\n• Podaj swój **nick z serwera Anarchia**.\n• Poczekaj na odpowiedź sprzedawcy **ObsShop**."),
            "sprzedaz": ("💰 Ticket: SPRZEDAŻ (Anarchia LF)", f"Witaj {interaction.user.mention}!\n\n**Notatka dla sprzedającego:**\n• Napisz, **co chcesz sprzedać** i podaj cenę w **kasie LF**.\n• Wyślij screeny itemów.\n• Podaj swój **nick z serwera Anarchia**."),
            "pomoc": ("🛠️ Ticket: POMOC", f"Witaj {interaction.user.mention}!\n\n**Notatka wsparcia:**\n• Opisz dokładnie swój problem lub pytanie.\n• Podaj swój **nick z gry**."),
            "inne": ("📩 Ticket: INNE", f"Witaj {interaction.user.mention}!\n\n**Notatka:**\n• Opisz szczegółowo swoją sprawę lub propozycję współpracy.")
        }
        title, desc = notes[choice]
        channel = await guild.create_text_channel(name=channel_name, category=interaction.channel.category, overwrites=overwrites)
        embed = discord.Embed(title=title, description=desc, color=discord.Color.green())
        embed.set_footer(text="ObsShop • System Ticketów Anarchia")
        await channel.send(content=f"{interaction.user.mention} " + " ".join(staff_mentions), embed=embed, view=CloseTicketView())
        await interaction.response.send_message(f"✅ Otworzono ticket: {channel.mention}", ephemeral=True)

class TicketSelectView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
        self.add_item(TicketSelect())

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
class ObsShopBot(commands.Bot):
    def __init__(self):
        super().__init__(command_prefix="!", intents=intents)

    async def setup_hook(self):
        self.add_view(TicketSelectView())
        self.add_view(CloseTicketView())
        await self.tree.sync()

bot = ObsShopBot()

@bot.event
async def on_ready():
    for guild in bot.guilds:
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
async def on_invite_create(invite: discord.Invite):
    invite_cache.setdefault(invite.guild.id, {})[invite.code] = invite.uses

@bot.event
async def on_invite_delete(invite: discord.Invite):
    if invite.guild.id in invite_cache:
        invite_cache[invite.guild.id].pop(invite.code, None)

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
        if title == "Wybierz z czego chcesz otrzymywać powiadomienia":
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
            "**1.1.** Zakaz wyzywania, obrażania innych użytkowników z wyjatkiem Ukraińców, floodowania oraz spamowania na czatach.\n"
            "**1.2.** Tworzenie ticketów bez potrzeby lub dla żartów będzie karane przez administrację.\n"
            "**1.3.** Administracja ma prawo do wyciszania, wyrzucania oraz banowania członków łamiących zasady.\n"
            "**1.4.** Zawsze można odwołać się od nadanej kary w tickecie, ale nie gwarantuje to jej zdjęcia.\n"
            "**1.5.** Nadużywanie funkcji serwera oraz komend bota jest zabronione.\n"
            "**1.6.** Wykorzystywanie błędów serwera lub bota jest zakazane.\n"
            "**1.7.** Zakaz reklamowania innych serwerów i sklepów bez zgody Właściciela.\n"
            "**1.8.** Zakaz wysyłania podejrzanych linków, wirusów oraz ofert z niewiarygodnych stron.\n\n"
            "**2. Bezpieczeństwo i handel (Anarchia LF)**\n"
            "**2.1.** Regulamin może zostać zaktualizowany przez administrację — śledź kanał ogłoszeń.\n"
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
            "**4.** Poczekaj na sprzedawcę **ObsShop** — wymianę robimy bezpiecznie na spawnie przez wymiane lub przez /gift.\n"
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
            "• Przelew na serwerze (`/pay <nick> <kwota>`) lub bezpośrednia wymiana na spawnie.\n\n"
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

class MarketModal(discord.ui.Modal, title="Ogłoszenie Sprzedam / Kupię"):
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

@bot.tree.command(name="sprzedam", description="Wysyła ofertę na kanał #sprzedam-kupie")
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

@bot.tree.command(name="konkurs", description="Tworzy konkurs na kanale #konkursy")
@app_commands.describe(nagroda="Co jest do wygrania", czas_minuty="Czas w minutach (np. 60)", wygrani="Liczba zwycięzców")
@is_admin_staff()
async def konkurs(interaction: discord.Interaction, nagroda: str, czas_minuty: app_commands.Range[int, 1, 10080], wygrani: app_commands.Range[int, 1, 20] = 1):
    target = interaction.guild.get_channel(GIVEAWAY_CHANNEL_ID) or interaction.channel
    end_time = discord.utils.utcnow() + datetime.timedelta(minutes=czas_minuty)
    timestamp = int(end_time.timestamp())
    view = GiveawayView(nagroda, wygrani, interaction.user)
    embed = discord.Embed(title="🎉 KONKURS • ObsShop", description=f"🎁 **Nagroda:** {nagroda}\n⏰ **Koniec:** <t:{timestamp}:R> (<t:{timestamp}:f>)", color=discord.Color.green())
    embed.add_field(name="🏆 Liczba zwycięzców:", value=str(wygrani), inline=True)
    embed.add_field(name="👥 Uczestnicy:", value="0", inline=True)
    embed.add_field(name="👑 Organizator:", value=interaction.user.mention, inline=True)
    embed.set_footer(text="Kliknij zielony przycisk poniżej, aby wziąć udział!")
    await interaction.response.send_message(f"✅ Uruchomiono konkurs na {target.mention}!", ephemeral=True)
    msg = await target.send(embed=embed, view=view)
    await asyncio.sleep(czas_minuty * 60)

    for item in view.children:
        item.disabled = True
        item.label = "Konkurs zakończony"
    if len(view.participants) == 0:
        end_embed = discord.Embed(title="🎉 KONKURS ZAKOŃCZONY", description=f"🎁 **Nagroda:** {nagroda}\n\n❌ Nikt nie wziął udziału.", color=discord.Color.red())
        await msg.edit(embed=end_embed, view=view)
    else:
        winners_ids = random.sample(list(view.participants), min(wygrani, len(view.participants)))
        winners_mentions = ", ".join(f"<@{uid}>" for uid in winners_ids)
        end_embed = discord.Embed(title="🎉 KONKURS ZAKOŃCZONY", description=f"🎁 **Nagroda**\n{nagroda}", color=discord.Color.dark_theme())
        end_embed.add_field(name="🏆 Liczba zwycięzców:", value=str(wygrani), inline=False)
        end_embed.add_field(name="👥 Uczestnicy:", value=str(len(view.participants)), inline=False)
        end_embed.add_field(name="👑 Organizator:", value=interaction.user.mention, inline=False)
        end_embed.add_field(name="🥇 Zwycięzcy:", value=winners_mentions, inline=False)
        end_embed.set_footer(text="ObsShop • Konkurs zakończony")
        await msg.edit(embed=end_embed, view=view)
        await target.send(f"🎉 **Konkurs zakończony!**\n🏆 **Zwycięzcy:** {winners_mentions}\n🎁 **Nagroda:** {nagroda}")

@bot.tree.command(name="drop", description="Spróbuj szczęścia i wylosuj nagrodę (co 2h)")
@app_commands.checks.cooldown(1, 7200.0, key=lambda i: i.user.id)
async def drop(interaction: discord.Interaction):
    if interaction.channel_id != DROP_CHANNEL_ID:
        interaction.command.reset_cooldown(interaction)
        return await interaction.response.send_message(f"Nieprawidłowy kanał! Użyj tej komendy na <#{DROP_CHANNEL_ID}>.")
    nagrody = ["Promocja -5%", "Promocja -10%", "Promocja -15%", "Promocja -20%", "Promocja -25%", "Promocja -30%", "Promocja -35%", "Promocja -40%", "własna rola"]
    if random.random() < 0.30:
        wygrana = random.choice(nagrody)
        embed = discord.Embed(title="✅ Wygrana", description=f"🥇 **Nagroda: {wygrana}**\n\n{interaction.user.mention}\nAby odebrać nagrodę stwórz ticket 📩 i wyślij screena tej wiadomości 📬\n\n🎮 | **Komenda /drop**\n🎲 | Można używać co 2h", color=discord.Color.green())
    else:
        embed = discord.Embed(title="[X] Przegrana", description="🎮 | **Komenda /drop**\n🎲 | Można używać co 2h", color=discord.Color.red())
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

@bot.tree.command(name="kolor", description="Zmień kolor swojego nicku na serwerze")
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
async def kolor(interaction: discord.Interaction, wybor: str, wlasny_hex: str = None):
    if interaction.channel_id != COMMANDS_CHANNEL_ID:
        return await interaction.response.send_message(f"Nieprawidłowy kanał! Użyj tej komendy na <#{COMMANDS_CHANNEL_ID}>.", ephemeral=True)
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

app = Flask("")

@app.route("/")
def home():
    return "ObsShop Bot dziala 24/7!"

def run_web():
    port = int(os.environ.get("PORT", 8080))
    app.run(host="0.0.0.0", port=port)

Thread(target=run_web, daemon=True).start()
bot.run(TOKEN)
