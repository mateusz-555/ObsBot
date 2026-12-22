import random
import os
from threading import Thread
from flask import Flask
import discord
from discord import app_commands
from discord.ext import commands

# ================= KONFIGURACJA =================
TOKEN = os.environ.get("TOKEN")
VERIFY_ROLE_ID = 1579781423030861894    # Zweryfikowany
WELCOME_CHANNEL_ID = 1579515820957106188 # #👋・powitania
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
LEGIT_CHANNEL_ID = 0     # Wpisz ID kanału #legit-check (lub zostaw 0)
AUTO_ROLE_ID = 0         # ID auto-roli po wejściu lub 0
# ================================================

def is_admin_staff():
    async def predicate(interaction: discord.Interaction) -> bool:
        user_roles = [r.id for r in interaction.user.roles]
        if any(r_id in user_roles for r_id in ADMIN_ROLE_IDS):
            return True
        await interaction.response.send_message("❌ Tej komendy może używać tylko **Właściciel**, **Zastępca** lub **Administrator**!", ephemeral=True)
        return False
    return app_commands.check(predicate)

intents = discord.Intents.default()
intents.message_content = True
intents.members = True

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
            "zakup": (
                "🛒 Ticket: ZAKUP (Anarchia LF)",
                f"Witaj {interaction.user.mention}!\n\n"
                "**Notatka przed zakupem:**\n"
                "• Napisz, **co dokładnie chcesz kupić** (itemy / klucze / sety / usługa).\n"
                "• Podaj **ile kasy LF** oferujesz.\n"
                "• Podaj swój **nick z serwera Anarchia**, żebyśmy mogli zrobić wymianę.\n"
                "• Poczekaj na odpowiedź sprzedawcy **ObsShop**."
            ),
            "sprzedaz": (
                "💰 Ticket: SPRZEDAŻ (Anarchia LF)",
                f"Witaj {interaction.user.mention}!\n\n"
                "**Notatka dla sprzedającego:**\n"
                "• Napisz, **co dokładnie chcesz sprzedać** i podaj swoją cenę w **kasie LF**.\n"
                "• Wyślij screeny itemów / ekwipunku, aby przyspieszyć wycenę.\n"
                "• Podaj swój **nick z serwera Anarchia**.\n"
                "• Administracja **ObsShop** wkrótce rozpatrzy Twoją ofertę."
            ),
            "pomoc": (
                "🛠️ Ticket: POMOC",
                f"Witaj {interaction.user.mention}!\n\n"
                "**Notatka wsparcia:**\n"
                "• Opisz dokładnie **na czym polega Twój problem** lub pytanie.\n"
                "• Jeśli sprawa dotyczy wymiany na Anarchii, podaj swój **nick z gry**.\n"
                "• Administracja **ObsShop** pomoże Ci najszybciej jak to możliwe."
            ),
            "inne": (
                "📩 Ticket: INNE",
                f"Witaj {interaction.user.mention}!\n\n"
                "**Notatka:**\n"
                "• Opisz szczegółowo swoją sprawę, pytanie lub propozycję współpracy.\n"
                "• Poczekaj na odpowiedź administracji **ObsShop**."
            )
        }

        title, desc = notes[choice]
        channel = await guild.create_text_channel(name=channel_name, category=interaction.channel.category, overwrites=overwrites)
        embed = discord.Embed(title=title, description=desc, color=discord.Color.green())
        embed.set_footer(text="ObsShop • System Ticketów Anarchia")

        mentions_text = f"{interaction.user.mention} " + " ".join(staff_mentions)
        await channel.send(content=mentions_text, embed=embed, view=CloseTicketView())
        await interaction.response.send_message(f"✅ Otworzono ticket: {channel.mention}", ephemeral=True)

class TicketSelectView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
        self.add_item(TicketSelect())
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
    print(f"Zalogowano jako {bot.user} | ObsShop 24/7 gotowy!")

@bot.event
async def on_raw_reaction_add(payload: discord.RawReactionActionEvent):
    if payload.user_id == bot.user.id or str(payload.emoji) != "✅":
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

    if message.author.id == bot.user.id and message.embeds and message.embeds[0].title == "Siema mordo":
        role = guild.get_role(VERIFY_ROLE_ID)
        member = payload.member or guild.get_member(payload.user_id)
        if role and member and role not in member.roles:
            try:
                await member.add_roles(role, reason="Weryfikacja reakcją ✅")
            except discord.Forbidden:
                print("Przesuń rolę bota wyżej niż rolę Zweryfikowany!")

@bot.event
async def on_member_join(member: discord.Member):
    if AUTO_ROLE_ID:
        role = member.guild.get_role(AUTO_ROLE_ID)
        if role:
            try:
                await member.add_roles(role)
            except discord.Forbidden:
                print("Przesuń rolę bota wyżej, aby mógł nadawać auto-rolę.")
    if WELCOME_CHANNEL_ID:
        channel = member.guild.get_channel(WELCOME_CHANNEL_ID)
        if channel:
            await channel.send(f"Siema {member.mention}! 👋 Witamy na **ObsShop**! Jesteś naszym **{member.guild.member_count}** użytkownikiem!")

@bot.event
async def on_member_remove(member: discord.Member):
    if WELCOME_CHANNEL_ID:
        channel = member.guild.get_channel(WELCOME_CHANNEL_ID)
        if channel:
            await channel.send(f"Gracz **{member.name}** opuścił serwer **ObsShop**. Żegnaj! 👋")

@bot.tree.command(name="weryfikacja", description="Wysyła panel weryfikacji z reakcją ✅")
@is_admin_staff()
async def weryfikacja(interaction: discord.Interaction):
    embed = discord.Embed(
        title="Siema mordo",
        description="Kliknij reakcję ✅ poniżej, aby zweryfikować swoje konto i odblokować resztę kanałów na serwerze.",
        color=discord.Color.dark_theme()
    )
    msg = await interaction.channel.send(embed=embed)
    await msg.add_reaction("✅")
    await interaction.response.send_message("✅ Wysłano panel weryfikacji!", ephemeral=True)

@bot.tree.command(name="tickety", description="Wysyła panel ticketów z rozwijaną listą wyboru")
@is_admin_staff()
async def tickety(interaction: discord.Interaction):
    embed = discord.Embed(
        title="ObsShop • TICKETY",
        description=(
            "Chcesz kupić lub sprzedać itemy za kasę LF? A może masz inne pytanie?\n\n"
            "Aby otworzyć ticket, rozwiń listę poniżej i wybierz odpowiednią kategorię!\n"
            "Po wybraniu kategorii opisz dokładnie swoją sprawę i poczekaj na odpowiedź administracji ObsShop."
        ),
        color=discord.Color.green()
    )
    embed.set_footer(text="ObsShop • System Ticketów Anarchia")
    await interaction.channel.send(embed=embed, view=TicketSelectView())
    await interaction.response.send_message("✅ Wysłano panel ticketów!", ephemeral=True)

class ShopModal(discord.ui.Modal, title="Ustaw cennik / ofertę ObsShop"):
    naglowek = discord.ui.TextInput(
        label="Tytuł oferty (np. Cennik Farm / Sety LF)",
        placeholder="np. 💰 Cennik ObsShop • Anarchia LF",
        default="💰 Cennik ObsShop • Anarchia LF",
        max_length=100
    )
    produkty = discord.ui.TextInput(
        label="Przedmioty i ceny (każdy w nowej linijce)",
        style=discord.TextStyle.paragraph,
        placeholder="• Farma dripów 100x100 — 100k LF\n• Set 4/3 + Miecz — 250k LF\n• Klucz epicki — 50k LF",
        max_length=2000
    )
    stopka = discord.ui.TextInput(
        label="Dodatkowa informacja na dole (opcjonalnie)",
        placeholder="Aby kupić, otwórz ticket w kategorii Zakup!",
        default="Aby kupić, otwórz ticket w kategorii Zakup!",
        required=False,
        max_length=150
    )

    async def on_submit(self, interaction: discord.Interaction):
        embed = discord.Embed(title=self.naglowek.value, description=self.produkty.value, color=discord.Color.gold())
        if self.stopka.value:
            embed.set_footer(text=self.stopka.value)
        await interaction.channel.send(embed=embed)
        await interaction.response.send_message("✅ Opublikowano nowy cennik!", ephemeral=True)

@bot.tree.command(name="sklep", description="Otwiera formularz do wpisania i wysłania cennika (pozycje jedna pod drugą)")
@is_admin_staff()
async def sklep(interaction: discord.Interaction):
    await interaction.response.send_modal(ShopModal())

@bot.tree.command(name="legit", description="Wystaw Legit Check po udanej wymianie w ObsShop")
@app_commands.describe(
    kupujacy="Kto kupił (wybierz z listy)",
    sprzedawca="Kto sprzedał (wybierz z listy)",
    zakup="Co kupiono (np. farma dripów 100x100)",
    kwota="Za ile kasy LF (np. 100k LF)",
    anonimowo="Czy ukryć nick kupującego jako Anonimowo?"
)
@app_commands.choices(anonimowo=[
    app_commands.Choice(name="Nie (pokaż nick kupującego)", value="nie"),
    app_commands.Choice(name="Tak (Anonimowo)", value="tak")
])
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

@bot.tree.command(name="drop", description="Spróbuj szczęścia i wylosuj nagrodę (co 2h)")
@app_commands.checks.cooldown(1, 7200.0, key=lambda i: i.user.id)
async def drop(interaction: discord.Interaction):
    nagrody = ["Promocja -5%", "Promocja -10%", "Promocja -15%", "Promocja -20%", "Promocja -25%", "Promocja -30%", "Promocja -35%", "Promocja -40%", "własna rola"]
    if random.random() < 0.30:
        wygrana = random.choice(nagrody)
        embed = discord.Embed(
            title="✅ Wygrana",
            description=f"🥇 **Nagroda: {wygrana}**\n\n{interaction.user.mention}\nAby odebrać nagrodę stwórz ticket 📩 i wyślij screena tej wiadomości 📬\n\n🎮 | **Komenda /drop**\n🎲 | Można używać co 2h",
            color=discord.Color.green()
        )
    else:
        embed = discord.Embed(title="[X] Przegrana", description="🎮 | **Komenda /drop**\n🎲 | Można używać co 2h", color=discord.Color.red())
    embed.set_footer(text="ObsShop")
    await interaction.response.send_message(embed=embed)

@drop.error
async def drop_error(interaction: discord.Interaction, error: app_commands.AppCommandError):
    if isinstance(error, app_commands.CommandOnCooldown):
        sekundy = int(error.retry_after)
        await interaction.response.send_message(f"⏳ Komendy `/drop` możesz używać co 2h! Spróbuj za **{sekundy // 3600}h {(sekundy % 3600) // 60}m**.", ephemeral=True)

@bot.tree.command(name="invites", description="Sprawdza liczbę zaproszeń użytkownika na serwerze")
@app_commands.describe(uzytkownik="Kogo zaproszenia sprawdzić")
async def invites(interaction: discord.Interaction, uzytkownik: discord.Member = None):
    target = uzytkownik or interaction.user
    try:
        guild_invites = await interaction.guild.invites()
        total_uses = sum(inv.uses for inv in guild_invites if inv.inviter and inv.inviter.id == target.id)
        embed = discord.Embed(title="📨 Zaproszenia • ObsShop", description=f"Użytkownik {target.mention} posiada obecnie **{total_uses}** zaproszeń!", color=discord.Color.blurple())
        embed.set_thumbnail(url=target.display_avatar.url)
        await interaction.response.send_message(embed=embed)
    except discord.Forbidden:
        await interaction.response.send_message("❌ Bot potrzebuje uprawnienia **Zarządzanie serwerem**, aby liczyć zaproszenia!", ephemeral=True)

@bot.tree.command(name="kolor", description="Zmień kolor swojego nicku na serwerze")
@app_commands.describe(wybor="Wybierz gotowy kolor z listy", wlasny_hex="Opcjonalnie wpisz własny kod koloru HEX (np. #ff0055)")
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

@bot.tree.command(name="clear", description="Usuwa wybraną liczbę wiadomości z kanału")
@app_commands.describe(ilosc="Liczba wiadomości do usunięcia (1-100)")
@is_admin_staff()
async def clear(interaction: discord.Interaction, ilosc: app_commands.Range[int, 1, 100]):
    await interaction.response.defer(ephemeral=True)
    deleted = await interaction.channel.purge(limit=ilosc)
    await interaction.followup.send(f"🧹 Usunięto **{len(deleted)}** wiadomości.", ephemeral=True)

@bot.tree.command(name="kick", description="Wyrzuca użytkownika z serwera")
@app_commands.describe(uzytkownik="Kogo wyrzucić", powod="Powód wyrzucenia")
@is_admin_staff()
async def kick(interaction: discord.Interaction, uzytkownik: discord.Member, powod: str = "Brak podanego powodu"):
    await uzytkownik.kick(reason=powod)
    await interaction.response.send_message(f"👢 Wyrzucono **{uzytkownik}** | Powód: {powod}")

@bot.tree.command(name="ban", description="Banuje użytkownika na serwerze")
@app_commands.describe(uzytkownik="Kogo zbanować", powod="Powód bana")
@is_admin_staff()
async def ban(interaction: discord.Interaction, uzytkownik: discord.Member, powod: str = "Brak podanego powodu"):
    await uzytkownik.ban(reason=powod)
    await interaction.response.send_message(f"🔨 Zbanowano **{uzytkownik}** | Powód: {powod}")

# --- MINI SERWER WWW DLA RENDER + UPTIMEROBOT ---
app = Flask("")

@app.route("/")
def home():
    return "ObsShop Bot dziala 24/7!"

def run_web():
    port = int(os.environ.get("PORT", 8080))
    app.run(host="0.0.0.0", port=port)

Thread(target=run_web, daemon=True).start()
bot.run(TOKEN)



