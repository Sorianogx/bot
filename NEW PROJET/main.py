import discord
from discord.ext import commands, tasks
from discord import app_commands
from dotenv import load_dotenv
import aiohttp
from PIL import Image, ImageDraw, ImageFont
import io
import os
import string
import random
from datetime import datetime, timedelta
from collections import defaultdict
import time

from keep_alive import keep_alive

load_dotenv()

intents = discord.Intents.default()
intents.message_content = True
intents.members = True
intents.voice_states = True
intents.guild_messages = True

bot = commands.Bot(command_prefix="!", intents=intents)

# ──────────────────────────────────────────────
#  CAPTCHA — Config
# ──────────────────────────────────────────────

VERIFIED_ROLE_ID = 1472267935149064458
captcha_db = {}  # {member_id: {"code": "ABC123", "guild_id": int, "attempts": int}}

# ──────────────────────────────────────────────
#  REPORTS — Config
# ──────────────────────────────────────────────

CATEGORY_REPORTS_ID = None  # L'ID de la catégorie sera défini automatiquement
reports_db = {}  # {ticket_number: {"user": user_id, "reported": reported_id, "channel": channel_id}}
ticket_counter = 0

# ──────────────────────────────────────────────
#  HELPER — Récupère le bon salon de log
# ──────────────────────────────────────────────

LOG_CHANNELS = {
    "arrivées":         "📑・log-arrivées",
    "départs":          "📑・log-départs",
    "sanctions":        "📑・log-sanctions",
    "warns":            "📑・log-warns",
    "bans":             "📑・log-bans",
    "kick":             "📑・log-kick",
    "roles":            "📑・log-changements-rôles",
    "staff":            "📑・log-staff-actions",
    "transactions":     "📑・log-transactions",
    "commandes":        "📑・log-commandes-bot",
    "vocal":            "📑・log-vocal",
    "messages":         "📑・log-messages",
    "reports_logs":     "📑・reports-joueur",
}

def get_log(guild, type_log):
    return discord.utils.get(guild.text_channels, name=LOG_CHANNELS.get(type_log, ""))

def get_reports_notif(guild):
    """Fonction dédiée pour le salon de notifications reports"""
    return discord.utils.get(guild.text_channels, name="📋・reports-joueur")


# ──────────────────────────────────────────────
#  HELPER — Génère l'image de log
# ──────────────────────────────────────────────

async def generer_image_log(action: str, cible, auteur) -> io.BytesIO:
    """Génère une image de log avec le nouveau design logs.png"""
    couleurs_texte = {
        "Ban":    (255, 80,  80),  "Unban":  (80,  220, 80),
        "Kick":   (255, 160, 30),  "Mute":   (255, 210, 0),
        "Warn":   (255, 180, 0),   "Unmute": (80,  220, 80),
        "Unwarn": (80,  220, 80),  "VocMute":(180, 80,  255),
        "VocUnmute": (80, 220, 80),
        "Auto-Spam": (255, 140, 0),
    }
    emojis_action = {
        "Ban": "⛔", "Kick": "👢", "Mute": "🔇", "VocMute": "🎙️", "VocUnmute": "🎤",
        "Warn": "⚠️", "Unmute": "🔊", "Unwarn": "✅", "Unban": "✅",
        "Auto-Spam": "🚫",
    }
    couleur_txt = couleurs_texte.get(action, (180, 180, 255))

    fond = Image.open("logs.png").convert("RGBA")

    # ── Avatar joueur ──────────────────────────────────
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(str(cible.display_avatar.url)) as resp:
                av_data = await resp.read()
        av_size = 450
        av = Image.open(io.BytesIO(av_data)).convert("RGBA").resize((av_size, av_size))
        mask_av = Image.new("L", (av_size, av_size), 0)
        ImageDraw.Draw(mask_av).ellipse((0, 0, av_size, av_size), fill=255)
        fond.paste(av, (460 - av_size//2, 501 - av_size//2), mask_av)
    except Exception:
        pass

    # ── Avatar staff ───────────────────────────────────
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(str(auteur.display_avatar.url)) as resp:
                av_staff_data = await resp.read()
        av_staff_size = 100
        av_staff = Image.open(io.BytesIO(av_staff_data)).convert("RGBA").resize((av_staff_size, av_staff_size))
        mask_staff = Image.new("L", (av_staff_size, av_staff_size), 0)
        ImageDraw.Draw(mask_staff).ellipse((0, 0, av_staff_size, av_staff_size), fill=255)
        fond.paste(av_staff, (260 - av_staff_size//2, 745 - av_staff_size//2), mask_staff)
    except Exception:
        pass

    fond_rgb = fond.convert("RGB")
    draw = ImageDraw.Draw(fond_rgb)

    font_action = ImageFont.truetype("AlfaSlabOne-Regular.ttf", 72)
    font_nom    = ImageFont.truetype("AlfaSlabOne-Regular.ttf", 48)
    font_small  = ImageFont.truetype("AlfaSlabOne-Regular.ttf", 30)

    # Action
    texte_action = f"{emojis_action.get(action, '')} {action}".strip()
    bbox = draw.textbbox((0,0), texte_action, font=font_action)
    tx = 740 + ((1300-740) - (bbox[2]-bbox[0])) // 2
    draw.text((tx, 397 - (bbox[3]-bbox[1])//2), texte_action, font=font_action, fill=couleur_txt)

    # Nom joueur
    bbox2 = draw.textbbox((0,0), cible.name, font=font_nom)
    tx2 = 740 + ((1300-740) - (bbox2[2]-bbox2[0])) // 2
    draw.text((tx2, 495 - (bbox2[3]-bbox2[1])//2), cible.name, font=font_nom, fill=(255,255,255))

    # Par staff + date
    par_txt  = f"Par : {auteur.name}"
    date_txt = datetime.now().strftime("%d/%m/%Y %H:%M")
    bbox4 = draw.textbbox((0,0), par_txt,  font=font_small)
    bbox5 = draw.textbbox((0,0), date_txt, font=font_small)
    draw.text((750,  675 - (bbox4[3]-bbox4[1])//2), par_txt,  font=font_small, fill=(180,180,180))
    draw.text((1300 - (bbox5[2]-bbox5[0]), 675 - (bbox5[3]-bbox5[1])//2), date_txt, font=font_small, fill=(180,180,180))

    buf = io.BytesIO()
    fond_rgb.save(buf, format="PNG")
    buf.seek(0)
    return buf


async def generer_image_log_raison(action: str, cible, auteur, raison: str) -> io.BytesIO:
    """Même chose mais avec la raison affichée"""
    buf = await generer_image_log(action, cible, auteur)
    # Recharge l'image pour ajouter la raison
    img = Image.open(buf).convert("RGB")
    draw = ImageDraw.Draw(img)
    font_raison = ImageFont.truetype("AlfaSlabOne-Regular.ttf", 38)
    raison_courte = raison[:35] + "..." if len(raison) > 35 else raison
    raison_txt = f"Raison : {raison_courte}"
    bbox3 = draw.textbbox((0,0), raison_txt, font=font_raison)
    tx3 = 740 + ((1300-740) - (bbox3[2]-bbox3[0])) // 2
    draw.text((tx3, 585 - (bbox3[3]-bbox3[1])//2), raison_txt, font=font_raison, fill=(210,210,210))
    buf2 = io.BytesIO()
    img.save(buf2, format="PNG")
    buf2.seek(0)
    return buf2


# ──────────────────────────────────────────────
#  SYSTÈME DE REPORTS COMPLET
# ──────────────────────────────────────────────

class ReportModal(discord.ui.Modal, title="🚨 Signaler un joueur"):
    joueur_signale = discord.ui.TextInput(
        label="Nom du joueur signalé",
        placeholder="Ex: @Pseudo ou ID Discord",
        required=True,
        max_length=100,
    )
    
    raison = discord.ui.TextInput(
        label="Raison du signalement",
        style=discord.TextStyle.long,
        placeholder="Décris précisément ce qui s'est passé...",
        required=True,
        max_length=1000,
    )
    
    preuves_urls = discord.ui.TextInput(
        label="Preuves (images/vidéos)",
        style=discord.TextStyle.long,
        placeholder="Colle les liens (images, vidéos, screenshots)... Un lien par ligne",
        required=False,
        max_length=1000,
    )
    
    contexte = discord.ui.TextInput(
        label="Contexte supplémentaire (optionnel)",
        style=discord.TextStyle.long,
        placeholder="Date, heure, lieu RP, témoins...",
        required=False,
        max_length=500,
    )

    async def on_submit(self, interaction: discord.Interaction):
        global ticket_counter
        await interaction.response.defer(ephemeral=True)
        
        guild = interaction.guild
        
        # Trouver le joueur signalé
        joueur_signale = None
        joueur_input = self.joueur_signale.value.strip()
        
        # Essayer de trouver par mention
        if joueur_input.startswith("<@") and joueur_input.endswith(">"):
            user_id = joueur_input.replace("<@", "").replace(">", "").replace("!", "")
            try:
                joueur_signale = guild.get_member(int(user_id))
            except:
                pass
        # Essayer par ID
        elif joueur_input.isdigit():
            try:
                joueur_signale = guild.get_member(int(joueur_input))
            except:
                pass
        # Essayer par nom
        else:
            joueur_signale = discord.utils.get(guild.members, name=joueur_input)
        
        if not joueur_signale:
            await interaction.followup.send(
                f"❌ Joueur `{joueur_input}` introuvable ! Utilise son @mention ou son ID Discord.",
                ephemeral=True
            )
            return
        
        if joueur_signale == interaction.user:
            await interaction.followup.send("❌ Tu ne peux pas te signaler toi-même !", ephemeral=True)
            return
        
        if joueur_signale.bot:
            await interaction.followup.send("❌ Tu ne peux pas signaler un bot !", ephemeral=True)
            return
        
        # ── Créer la catégorie si elle n'existe pas ──────────────
        global CATEGORY_REPORTS_ID
        category = discord.utils.get(guild.categories, name="🎟️ TICKETS")
        
        if not category:
            category = await guild.create_category("🎟️ TICKETS")
            # Permissions par défaut : personne ne voit
            await category.set_permissions(guild.default_role, view_channel=False)
        
        CATEGORY_REPORTS_ID = category.id
        
        # ── Créer le salon privé ─────────────────────────────────
        ticket_counter += 1
        ticket_number = ticket_counter
        
        channel_name = f"report-{joueur_signale.name}"
        
        # Permissions : auteur + signalé + admins
        overwrites = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            interaction.user: discord.PermissionOverwrite(
                view_channel=True,
                send_messages=True,
                read_message_history=True
            ),
            joueur_signale: discord.PermissionOverwrite(
                view_channel=True,
                send_messages=True,
                read_message_history=True
            ),
            guild.me: discord.PermissionOverwrite(view_channel=True, send_messages=True)
        }
        
        # Ajouter tous les admins/modos
        for member in guild.members:
            if member.guild_permissions.administrator or member.guild_permissions.manage_messages:
                overwrites[member] = discord.PermissionOverwrite(
                    view_channel=True,
                    send_messages=True,
                    read_message_history=True,
                    manage_channels=True
                )
        
        ticket_channel = await guild.create_text_channel(
            name=channel_name,
            category=category,
            overwrites=overwrites
        )
        
        # Sauvegarder dans la DB
        reports_db[ticket_number] = {
            "user": interaction.user.id,
            "reported": joueur_signale.id,
            "channel": ticket_channel.id
        }
        
        # ── Embed du report dans le ticket ───────────────────────
        embed_ticket = discord.Embed(
            title=f"🚨 Ticket #{ticket_number} — Signalement",
            description=f"**Joueur signalé :** {joueur_signale.mention}\n**Signalé par :** {interaction.user.mention}",
            color=discord.Color.red()
        )
        embed_ticket.add_field(name="📋 Raison", value=self.raison.value, inline=False)
        
        if self.contexte.value:
            embed_ticket.add_field(name="📝 Contexte", value=self.contexte.value, inline=False)
        
        if self.preuves_urls.value:
            embed_ticket.add_field(name="🔗 Preuves", value=self.preuves_urls.value, inline=False)
        
        embed_ticket.set_thumbnail(url=str(joueur_signale.display_avatar.url))
        embed_ticket.set_footer(text=f"Ticket ouvert le")
        embed_ticket.timestamp = discord.utils.utcnow()
        
        # View avec boutons
        view = TicketView(ticket_number, interaction.user, joueur_signale)
        
        await ticket_channel.send(
            f"🚨 {interaction.user.mention} {joueur_signale.mention}\n"
            f"**Staff :** Un nouveau signalement a été créé. Prenez connaissance des faits ci-dessous.",
            embed=embed_ticket,
            view=view
        )
        
        # ── 1️⃣ LOGS dans 📑・reports-joueur ──────────────────────
        log_channel = get_log(guild, "reports_logs")
        if log_channel:
            embed_log = discord.Embed(
                title=f"📑 LOG — Ticket #{ticket_number}",
                description=f"**Signalé :** {joueur_signale.mention} (`{joueur_signale.id}`)\n**Par :** {interaction.user.mention} (`{interaction.user.id}`)",
                color=discord.Color.blue()
            )
            embed_log.add_field(name="📋 Raison", value=self.raison.value, inline=False)
            if self.contexte.value:
                embed_log.add_field(name="📝 Contexte", value=self.contexte.value, inline=False)
            if self.preuves_urls.value:
                embed_log.add_field(name="🔗 Preuves", value=self.preuves_urls.value, inline=False)
            embed_log.add_field(name="🎫 Salon", value=ticket_channel.mention, inline=True)
            embed_log.set_thumbnail(url=str(joueur_signale.display_avatar.url))
            embed_log.timestamp = discord.utils.utcnow()
            await log_channel.send(embed=embed_log)
        
        # ── 2️⃣ NOTIFICATION STAFF dans 📋・reports-joueur ────────
        notif_channel = get_reports_notif(guild)
        if notif_channel:
            embed_notif = discord.Embed(
                title="🚨 Nouveau Signalement",
                description=f"**Ticket #{ticket_number}** créé par {interaction.user.mention}",
                color=discord.Color.orange()
            )
            embed_notif.add_field(name="👤 Signalé", value=joueur_signale.mention, inline=True)
            embed_notif.add_field(name="📋 Raison", value=self.raison.value[:100] + "..." if len(self.raison.value) > 100 else self.raison.value, inline=False)
            embed_notif.add_field(name="🎫 Salon", value=ticket_channel.mention, inline=True)
            embed_notif.set_footer(text="⚠️ Staff : Un nouveau report nécessite votre attention !")
            embed_notif.timestamp = discord.utils.utcnow()
            
            # Mention des staffs pour attirer leur attention
            staff_role = discord.utils.get(guild.roles, name="Staff")
            mention_text = staff_role.mention if staff_role else ""
            
            await notif_channel.send(content=mention_text, embed=embed_notif)
        
        await interaction.followup.send(
            f"✅ Ton signalement a été créé ! Rendez-vous dans {ticket_channel.mention}",
            ephemeral=True
        )


class TicketView(discord.ui.View):
    def __init__(self, ticket_number: int, auteur: discord.Member, signale: discord.Member):
        super().__init__(timeout=None)
        self.ticket_number = ticket_number
        self.auteur = auteur
        self.signale = signale
    
    @discord.ui.button(label="👥 Ajouter quelqu'un", style=discord.ButtonStyle.blurple, emoji="➕")
    async def add_user(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not interaction.user.guild_permissions.manage_messages:
            await interaction.response.send_message("❌ Réservé au staff !", ephemeral=True)
            return
        
        await interaction.response.send_modal(AddUserModal(interaction.channel))
    
    @discord.ui.button(label="🔒 Fermer le ticket", style=discord.ButtonStyle.red, emoji="🗑️")
    async def close_ticket(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not interaction.user.guild_permissions.manage_messages:
            await interaction.response.send_message("❌ Réservé au staff !", ephemeral=True)
            return
        
        await interaction.response.defer()
        
        # Créer un transcript
        transcript = f"📋 **TRANSCRIPT DU TICKET #{self.ticket_number}**\n\n"
        transcript += f"**Signalé :** {self.signale.name} ({self.signale.id})\n"
        transcript += f"**Signalé par :** {self.auteur.name} ({self.auteur.id})\n"
        transcript += f"**Fermé par :** {interaction.user.name} ({interaction.user.id})\n"
        transcript += f"**Date de fermeture :** {datetime.now().strftime('%d/%m/%Y %H:%M')}\n\n"
        transcript += "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
        
        # Récupérer les messages
        async for message in interaction.channel.history(limit=100, oldest_first=True):
            if not message.author.bot or message.embeds:
                transcript += f"[{message.created_at.strftime('%H:%M')}] {message.author.name}: {message.content}\n"
                if message.attachments:
                    for att in message.attachments:
                        transcript += f"  📎 {att.url}\n"
        
        # Sauvegarder le transcript
        transcript_file = io.BytesIO(transcript.encode('utf-8'))
        transcript_file.seek(0)
        
        # ── 1️⃣ Envoyer dans 📑・reports-joueur (LOGS) ────────────
        log_channel = get_log(interaction.guild, "reports_logs")
        if log_channel:
            embed_log = discord.Embed(
                title=f"📑 Ticket #{self.ticket_number} — FERMÉ",
                description=f"**Signalé :** {self.signale.mention}\n**Fermé par :** {interaction.user.mention}",
                color=discord.Color.dark_gray()
            )
            embed_log.timestamp = discord.utils.utcnow()
            await log_channel.send(
                embed=embed_log,
                file=discord.File(transcript_file, filename=f"ticket-{self.ticket_number}.txt")
            )
        
        # ── 2️⃣ Envoyer dans 📋・reports-joueur (NOTIF STAFF) ─────
        transcript_file.seek(0)  # Reset pour réutiliser
        notif_channel = get_reports_notif(interaction.guild)
        if notif_channel:
            embed_notif = discord.Embed(
                title=f"🔒 Ticket #{self.ticket_number} fermé",
                description=f"**Signalé :** {self.signale.mention}\n**Fermé par :** {interaction.user.mention}",
                color=discord.Color.green()
            )
            embed_notif.timestamp = discord.utils.utcnow()
            await notif_channel.send(
                embed=embed_notif,
                file=discord.File(transcript_file, filename=f"ticket-{self.ticket_number}.txt")
            )
        
        # Supprimer le salon
        await interaction.channel.send("🔒 **Ticket fermé !** Le salon sera supprimé dans 5 secondes...")
        await discord.utils.sleep_until(discord.utils.utcnow() + timedelta(seconds=5))
        await interaction.channel.delete()
        
        # Retirer de la DB
        if self.ticket_number in reports_db:
            del reports_db[self.ticket_number]


class AddUserModal(discord.ui.Modal, title="➕ Ajouter une personne"):
    user_input = discord.ui.TextInput(
        label="Utilisateur à ajouter",
        placeholder="@mention, nom ou ID Discord",
        required=True,
        max_length=100,
    )
    
    def __init__(self, channel):
        super().__init__()
        self.channel = channel
    
    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        
        user_input = self.user_input.value.strip()
        guild = interaction.guild
        
        # Trouver l'utilisateur
        user = None
        if user_input.startswith("<@") and user_input.endswith(">"):
            user_id = user_input.replace("<@", "").replace(">", "").replace("!", "")
            try:
                user = guild.get_member(int(user_id))
            except:
                pass
        elif user_input.isdigit():
            try:
                user = guild.get_member(int(user_input))
            except:
                pass
        else:
            user = discord.utils.get(guild.members, name=user_input)
        
        if not user:
            await interaction.followup.send(f"❌ Utilisateur `{user_input}` introuvable !", ephemeral=True)
            return
        
        # Ajouter les permissions
        await self.channel.set_permissions(
            user,
            view_channel=True,
            send_messages=True,
            read_message_history=True
        )
        
        await self.channel.send(f"➕ {user.mention} a été ajouté au ticket par {interaction.user.mention}")
        await interaction.followup.send(f"✅ {user.mention} a été ajouté au ticket !", ephemeral=True)


@bot.tree.command(name="report", description="🚨 Signaler un joueur (ouvre un ticket privé)")
async def report_cmd(interaction: discord.Interaction):
    await interaction.response.send_modal(ReportModal())


# ──────────────────────────────────────────────
#  MODAL — Formulaire principal de l'embed
# ──────────────────────────────────────────────

class EmbedModal(discord.ui.Modal, title="✨ Créer un Embed"):

    embed_title = discord.ui.TextInput(
        label="🏷️ Titre",
        placeholder="Le titre de ton embed... (emojis OK 🎉)",
        required=False,
        max_length=256,
    )
    description = discord.ui.TextInput(
        label="📝 Description",
        style=discord.TextStyle.long,
        placeholder="Ta description ici... supporte les emojis 🔥✨🚀, le markdown **gras**, *italique*, etc.",
        required=False,
        max_length=4000,
    )
    couleur = discord.ui.TextInput(
        label="🎨 Couleur hex",
        placeholder="ex: ff5733  •  par défaut : 5865f2 (bleu Discord)",
        required=False,
        max_length=7,
    )
    image_url = discord.ui.TextInput(
        label="🖼️ URL de l'image principale",
        placeholder="https://... (image affichée en grand en bas)",
        required=False,
    )
    footer = discord.ui.TextInput(
        label="👣 Footer",
        placeholder="Texte du footer... ex: Made with ❤️  •  Mon Serveur",
        required=False,
        max_length=2048,
    )

    def __init__(
        self,
        *,
        auteur: str = None,
        thumbnail: str = None,
        channel: discord.TextChannel = None,
        sender: discord.Member = None,
    ):
        super().__init__()
        self.auteur = auteur
        self.thumbnail = thumbnail
        self.target_channel = channel
        self.sender = sender

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)

        raw_color = self.couleur.value.strip().lstrip("#")
        try:
            couleur_val = int(raw_color, 16) if raw_color else 0x5865F2
        except ValueError:
            couleur_val = 0x5865F2

        embed = discord.Embed(color=discord.Color(couleur_val))

        if self.embed_title.value:
            embed.title = self.embed_title.value

        if self.description.value:
            embed.description = self.description.value

        if self.footer.value:
            embed.set_footer(
                text=self.footer.value,
                icon_url=str(self.sender.display_avatar.url) if self.sender else None,
            )

        if self.image_url.value:
            embed.set_image(url=self.image_url.value)

        if self.thumbnail:
            embed.set_thumbnail(url=self.thumbnail)

        if self.auteur:
            embed.set_author(
                name=self.auteur,
                icon_url=str(self.sender.display_avatar.url) if self.sender else None,
            )

        embed.timestamp = discord.utils.utcnow()

        target = self.target_channel or interaction.channel
        await target.send(embed=embed)

        await interaction.followup.send(
            f"✅ Embed envoyé dans {target.mention} !", ephemeral=True
        )

    async def on_error(self, interaction: discord.Interaction, error: Exception):
        try:
            await interaction.response.send_message(
                f"❌ Une erreur est survenue : `{error}`", ephemeral=True
            )
        except discord.InteractionResponded:
            await interaction.followup.send(
                f"❌ Une erreur est survenue : `{error}`", ephemeral=True
            )


class EmbedView(discord.ui.View):
    def __init__(self, auteur, thumbnail, channel, sender):
        super().__init__(timeout=120)
        self.auteur = auteur
        self.thumbnail = thumbnail
        self.channel = channel
        self.sender = sender

    @discord.ui.button(label="✏️ Créer l'embed", style=discord.ButtonStyle.blurple, emoji="🎨")
    async def open_modal(self, interaction: discord.Interaction, button: discord.ui.Button):
        modal = EmbedModal(
            auteur=self.auteur,
            thumbnail=self.thumbnail,
            channel=self.channel,
            sender=self.sender,
        )
        await interaction.response.send_modal(modal)

    @discord.ui.button(label="Annuler", style=discord.ButtonStyle.grey, emoji="✖️")
    async def cancel(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.edit_message(
            content="❌ Création d'embed annulée.", view=None
        )


@bot.tree.command(name="embed", description="🎨 Crée un embed ultra personnalisé via un formulaire")
@app_commands.describe(
    salon="Salon où envoyer l'embed (défaut : ce salon)",
    auteur="Nom d'auteur affiché en haut de l'embed",
    thumbnail="URL de la miniature (petite image en haut à droite)",
)
async def embed_cmd(
    interaction: discord.Interaction,
    salon: discord.TextChannel = None,
    auteur: str = None,
    thumbnail: str = None,
):
    lines = ["🎨 **Récap de ton embed :**"]
    lines.append(f"• Salon cible : {salon.mention if salon else interaction.channel.mention}")
    if auteur:
        lines.append(f"• Auteur : **{auteur}**")
    if thumbnail:
        lines.append(f"• Thumbnail : `{thumbnail}`")
    lines.append("\nClique sur le bouton pour remplir le contenu !")

    view = EmbedView(
        auteur=auteur,
        thumbnail=thumbnail,
        channel=salon,
        sender=interaction.user,
    )
    await interaction.response.send_message("\n".join(lines), view=view, ephemeral=True)


@bot.event
async def on_member_remove(member):
    log_dep = get_log(member.guild, "départs")
    if log_dep:
        embed_dep = discord.Embed(
            title="📤 Membre parti",
            description=f"**{member.name}** a quitté le serveur.",
            color=discord.Color.red()
        )
        embed_dep.set_thumbnail(url=str(member.display_avatar.url))
        roles = [r.mention for r in member.roles if r.name != "@everyone"]
        embed_dep.add_field(name="🎭 Rôles", value=", ".join(roles) if roles else "Aucun", inline=False)
        embed_dep.add_field(name="👥 Membres total", value=str(member.guild.member_count), inline=True)
        embed_dep.timestamp = discord.utils.utcnow()
        await log_dep.send(embed=embed_dep)

    channel = discord.utils.get(member.guild.text_channels, name="👋🏼・𝖠𝗎-𝗋𝖾𝗏𝗈𝗂𝗋")
    if not channel:
        return

    async with aiohttp.ClientSession() as session:
        async with session.get(str(member.display_avatar.url)) as resp:
            avatar_data = await resp.read()

    fond = Image.open("fond.png").convert("RGB").resize((800, 300))
    draw = ImageDraw.Draw(fond)

    avatar_size = 150
    avatar_x = (800 - avatar_size) // 2
    avatar_y = (300 - avatar_size) // 2
    avatar = Image.open(io.BytesIO(avatar_data)).convert("RGBA").resize((avatar_size, avatar_size))
    mask = Image.new("L", (avatar_size, avatar_size), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, avatar_size, avatar_size), fill=255)
    fond.paste(avatar, (avatar_x, avatar_y), mask)

    font_nom = ImageFont.truetype("Pricedown Bl.otf", 42)
    texte_nom = "A une prochaine fois..."
    bbox = draw.textbbox((0, 0), texte_nom, font=font_nom)
    text_w = bbox[2] - bbox[0]
    text_x = (800 - text_w) // 2
    text_y = avatar_y + avatar_size + 8
    draw.text((text_x, text_y), texte_nom, font=font_nom, fill=(255, 255, 255))

    font_date = ImageFont.truetype("Pricedown Bl.otf", 22)
    now = datetime.now()
    texte_date = now.strftime("%d/%m/%Y")
    texte_heure = now.strftime("%H:%M")
    bbox_d = draw.textbbox((0, 0), texte_date, font=font_date)
    bbox_h = draw.textbbox((0, 0), texte_heure, font=font_date)
    draw.text((800 - (bbox_d[2] - bbox_d[0]) - 12, 230), texte_date, font=font_date, fill=(255, 255, 255))
    draw.text((800 - (bbox_h[2] - bbox_h[0]) - 12, 258), texte_heure, font=font_date, fill=(200, 200, 200))

    buffer = io.BytesIO()
    fond.save(buffer, format="PNG")
    buffer.seek(0)
    await channel.send(file=discord.File(buffer, filename="aurevoir.png"))


class StatutView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Comment rejoindre ?", style=discord.ButtonStyle.grey, custom_id="how_to_join", emoji="❓")
    async def how_to_join(self, interaction: discord.Interaction, button: discord.ui.Button):
        server = os.getenv("FIVEM_SERVER")
        tuto = os.getenv("FIVEM_TUTO")

        message = (
            f"# 🎮 Comment rejoindre le serveur ?\n\n"
            f"**1️⃣** — Ouvre **FiveM**\n"
            f"**2️⃣** — Copie l'IP : `{server}`\n"
            f"**3️⃣** — Appuie sur **F8** dans FiveM\n"
            f"**4️⃣** — Tape : `connect {server}` dans la console\n"
            f"**5️⃣** — Ça lance automatiquement !\n"
            f"**6️⃣** — Bonne game à toi ! 🎉\n\n"
            f"💡 **BONUS** — Vide ton cache FiveM avant de te connecter pour éviter les bugs !\n"
            f"> `C:\\Users\\TON_NOM\\AppData\\Local\\FiveM\\FiveM.app\\cache`"
        )

        tuto_file = None
        if tuto:
            tuto_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), tuto)
            if not os.path.exists(tuto_path):
                tuto_path = tuto
            if os.path.exists(tuto_path):
                tuto_file = discord.File(tuto_path, filename="tuto.png")

        if tuto_file:
            await interaction.response.send_message(message, file=tuto_file, ephemeral=True)
        else:
            await interaction.response.send_message(message, ephemeral=True)


@bot.tree.command(name="statut", description="📡 Affiche le statut du serveur FiveM")
async def statut_cmd(interaction: discord.Interaction):
    await interaction.response.defer()

    server = os.getenv("FIVEM_SERVER", "").strip().replace("http://", "").replace("https://", "")
    url    = f"http://{server}/info.json"
    print(f"[STATUT] 🔍 Requête vers : {url}")

    en_ligne     = False
    nom_serveur  = "World RP"
    desc_serveur = ""
    nb_joueurs   = 0
    max_players  = "?"

    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url, timeout=aiohttp.ClientTimeout(total=10)) as resp:
                print(f"[STATUT] 📡 HTTP {resp.status}")
                if resp.status == 200:
                    en_ligne = True
                    data = await resp.json(content_type=None)
                    nom_serveur  = data.get("vars", {}).get("sv_projectName", "World RP")
                    desc_serveur = data.get("vars", {}).get("sv_projectDesc", "")
                    max_players  = data.get("vars", {}).get("sv_maxClients", "?")
                    try:
                        async with session.get(f"http://{server}/players.json", timeout=aiohttp.ClientTimeout(total=10)) as r2:
                            players    = await r2.json(content_type=None)
                            nb_joueurs = len(players)
                    except Exception:
                        nb_joueurs = 0
    except Exception as e:
        print(f"[STATUT] ❌ Erreur connexion : {e}")

    fond = Image.open("fond.png").convert("RGB").resize((800, 300))
    overlay_color = (30, 180, 80, 110) if en_ligne else (200, 30, 30, 120)
    overlay = Image.new("RGBA", (800, 300), overlay_color)
    fond = Image.alpha_composite(fond.convert("RGBA"), overlay).convert("RGB")
    draw = ImageDraw.Draw(fond)

    f_titre = ImageFont.truetype("Pricedown Bl.otf", 46)
    f_sub   = ImageFont.truetype("Pricedown Bl.otf", 26)
    f_small = ImageFont.truetype("Pricedown Bl.otf", 20)

    statut_txt = "🟢  EN LIGNE" if en_ligne else "🔴  HORS LIGNE"
    bbox = draw.textbbox((0,0), statut_txt, font=f_titre)
    draw.text(((800-(bbox[2]-bbox[0]))//2, 20), statut_txt, font=f_titre, fill=(255,255,255))

    bbox2 = draw.textbbox((0,0), nom_serveur, font=f_sub)
    draw.text(((800-(bbox2[2]-bbox2[0]))//2, 90), nom_serveur, font=f_sub, fill=(220,220,220))

    if desc_serveur:
        desc = desc_serveur[:55] + "..." if len(desc_serveur) > 55 else desc_serveur
        bbox3 = draw.textbbox((0,0), desc, font=f_small)
        draw.text(((800-(bbox3[2]-bbox3[0]))//2, 130), desc, font=f_small, fill=(180,180,180))

    joueurs_txt = f"Joueurs : {nb_joueurs} / {max_players}"
    bbox4 = draw.textbbox((0,0), joueurs_txt, font=f_sub)
    draw.text(((800-(bbox4[2]-bbox4[0]))//2, 170), joueurs_txt, font=f_sub, fill=(255,255,255))

    ip_txt = f"IP : {server}"
    bbox5 = draw.textbbox((0,0), ip_txt, font=f_small)
    draw.text(((800-(bbox5[2]-bbox5[0]))//2, 215), ip_txt, font=f_small, fill=(200,200,200))

    now_str = datetime.now().strftime("%d/%m/%Y  %H:%M")
    bbox_d = draw.textbbox((0,0), now_str, font=f_small)
    draw.text((800-(bbox_d[2]-bbox_d[0])-12, 270), now_str, font=f_small, fill=(200,200,200))
    draw.text((12, 270), "World RP • Statut en temps réel", font=f_small, fill=(200,200,200))

    buf = io.BytesIO()
    fond.save(buf, format="PNG")
    buf.seek(0)

    view = StatutView()
    await interaction.followup.send(file=discord.File(buf, filename="statut.png"), view=view)


server_en_ligne = None

@tasks.loop(minutes=2)
async def check_serveur():
    global server_en_ligne

    server = os.getenv("FIVEM_SERVER", "").strip().replace("http://", "").replace("https://", "")
    url    = f"http://{server}/info.json"

    en_ligne    = False
    nom_serveur = os.getenv("SERVER_NAME", "World RP V2")
    nb_joueurs  = 0
    max_players = "?"

    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url, timeout=aiohttp.ClientTimeout(total=10)) as resp:
                if resp.status == 200:
                    en_ligne = True
                    data = await resp.json(content_type=None)
                    nom_serveur = data.get("vars", {}).get("sv_projectName", nom_serveur)
                    max_players = data.get("vars", {}).get("sv_maxClients", "?")
                    try:
                        async with session.get(f"http://{server}/players.json", timeout=aiohttp.ClientTimeout(total=10)) as r2:
                            players    = await r2.json(content_type=None)
                            nb_joueurs = len(players)
                    except Exception:
                        nb_joueurs = 0
    except Exception as e:
        print(f"[CHECK_SERVEUR] ❌ {e}")

    print(f"[CHECK_SERVEUR] {'🟢' if en_ligne else '🔴'} {nom_serveur} | {nb_joueurs}/{max_players} joueurs")

    if en_ligne:
        activite = discord.Activity(
            type=discord.ActivityType.playing,
            name=f"{nom_serveur} | {nb_joueurs}/{max_players} joueurs"
        )
    else:
        activite = discord.Activity(
            type=discord.ActivityType.watching,
            name=f"{nom_serveur} | Hors ligne 🔴"
        )
    await bot.change_presence(status=discord.Status.online, activity=activite)

    def trouver_salon(guild):
        return guild.get_channel(1472268063784177819)

    if server_en_ligne is False and en_ligne is True:
        for guild in bot.guilds:
            channel = trouver_salon(guild)
            if channel:
                embed = discord.Embed(
                    title="🔄 Reboot terminé !",
                    description="Le serveur FiveM vient de redémarrer et est de nouveau **en ligne** ! 🟢\nVous pouvez vous reconnecter.",
                    color=discord.Color.green()
                )
                embed.add_field(name="🌐 IP", value=f"`{server}`", inline=False)
                embed.timestamp = discord.utils.utcnow()
                await channel.send(embed=embed)

    if server_en_ligne is True and en_ligne is False:
        for guild in bot.guilds:
            channel = trouver_salon(guild)
            if channel:
                embed = discord.Embed(
                    title="⚠️ Serveur en cours de reboot",
                    description="Le serveur FiveM est actuellement **hors ligne**. 🔴\nUn redémarrage est en cours, merci de patienter...",
                    color=discord.Color.orange()
                )
                embed.timestamp = discord.utils.utcnow()
                await channel.send(embed=embed)

    server_en_ligne = en_ligne


async def envoyer_dm_suggestion(membre, interaction, embed, acceptee: bool):
    try:
        fond = Image.open("fond.png").convert("RGB").resize((800, 300))
        draw = ImageDraw.Draw(fond)

        couleur_overlay = (0, 180, 0, 80) if acceptee else (180, 0, 0, 80)
        overlay = Image.new("RGBA", (800, 300), couleur_overlay)
        fond_rgba = fond.convert("RGBA")
        fond_rgba = Image.alpha_composite(fond_rgba, overlay)
        fond = fond_rgba.convert("RGB")
        draw = ImageDraw.Draw(fond)

        async with aiohttp.ClientSession() as session:
            async with session.get(str(membre.display_avatar.url)) as resp:
                avatar_data = await resp.read()

        avatar_size = 120
        avatar_x = (800 - avatar_size) // 2
        avatar_y = 30
        avatar = Image.open(io.BytesIO(avatar_data)).convert("RGBA").resize((avatar_size, avatar_size))
        mask = Image.new("L", (avatar_size, avatar_size), 0)
        ImageDraw.Draw(mask).ellipse((0, 0, avatar_size, avatar_size), fill=255)
        fond.paste(avatar, (avatar_x, avatar_y), mask)

        font_titre = ImageFont.truetype("Pricedown Bl.otf", 40)
        font_sub = ImageFont.truetype("Pricedown Bl.otf", 24)

        texte = "Suggestion acceptee !" if acceptee else "Suggestion refusee..."
        couleur_texte = (100, 255, 100) if acceptee else (255, 100, 100)

        bbox = draw.textbbox((0, 0), texte, font=font_titre)
        t_x = (800 - (bbox[2] - bbox[0])) // 2
        draw.text((t_x, 165), texte, font=font_titre, fill=couleur_texte)

        sous_texte = "Merci pour ta contribution !" if acceptee else "Ne te decourage pas !"
        bbox2 = draw.textbbox((0, 0), sous_texte, font=font_sub)
        s_x = (800 - (bbox2[2] - bbox2[0])) // 2
        draw.text((s_x, 215), sous_texte, font=font_sub, fill=(220, 220, 220))

        font_date = ImageFont.truetype("Pricedown Bl.otf", 20)
        now = datetime.now()
        texte_date = now.strftime("%d/%m/%Y  %H:%M")
        bbox_d = draw.textbbox((0, 0), texte_date, font=font_date)
        draw.text((800 - (bbox_d[2] - bbox_d[0]) - 12, 268), texte_date, font=font_date, fill=(200, 200, 200))

        buffer = io.BytesIO()
        fond.save(buffer, format="PNG")
        buffer.seek(0)

        dm_embed = discord.Embed(
            title="✅ Suggestion acceptée !" if acceptee else "❌ Suggestion refusée",
            description=f"**Ta suggestion :**\n{embed.description}",
            color=discord.Color.green() if acceptee else discord.Color.red()
        )
        dm_embed.add_field(name="Décision de", value=interaction.user.name, inline=True)
        dm_embed.add_field(name="Serveur", value=interaction.guild.name, inline=True)
        dm_embed.set_footer(text="Merci pour ta contribution ! 🎉" if acceptee else "Ne te décourage pas, continue à proposer ! 💪")
        dm_embed.timestamp = discord.utils.utcnow()

        await membre.send(file=discord.File(buffer, filename="notification.png"), embed=dm_embed)

    except discord.Forbidden:
        pass
    except Exception as e:
        print(f"Erreur DM suggestion : {e}")


class SuggestionView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Accepter", style=discord.ButtonStyle.green, emoji="✅", custom_id="suggestion_accept")
    async def accepter(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not interaction.user.guild_permissions.manage_messages:
            await interaction.response.send_message("❌ Tu n'as pas la permission de faire ça !", ephemeral=True)
            return

        await interaction.response.defer(ephemeral=True)

        embed = interaction.message.embeds[0]
        embed.color = discord.Color.green()
        embed.set_footer(text=f"✅ Acceptée par {interaction.user.name}")
        for child in self.children:
            child.disabled = True
        await interaction.message.edit(embed=embed, view=self)

        auteur_name = embed.author.name if embed.author else None
        if auteur_name:
            membre = discord.utils.get(interaction.guild.members, name=auteur_name)
            if membre:
                await envoyer_dm_suggestion(membre, interaction, embed, acceptee=True)

        await interaction.followup.send("✅ Suggestion acceptée et auteur notifié !", ephemeral=True)

    @discord.ui.button(label="Refuser", style=discord.ButtonStyle.red, emoji="❌", custom_id="suggestion_refuse")
    async def refuser(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not interaction.user.guild_permissions.manage_messages:
            await interaction.response.send_message("❌ Tu n'as pas la permission de faire ça !", ephemeral=True)
            return

        await interaction.response.defer(ephemeral=True)

        embed = interaction.message.embeds[0]
        embed.color = discord.Color.red()
        embed.set_footer(text=f"❌ Refusée par {interaction.user.name}")
        for child in self.children:
            child.disabled = True
        await interaction.message.edit(embed=embed, view=self)

        auteur_name = embed.author.name if embed.author else None
        if auteur_name:
            membre = discord.utils.get(interaction.guild.members, name=auteur_name)
            if membre:
                await envoyer_dm_suggestion(membre, interaction, embed, acceptee=False)

        await interaction.followup.send("❌ Suggestion refusée et auteur notifié !", ephemeral=True)


class SuggestionModal(discord.ui.Modal, title="💡 Faire une suggestion"):
    suggestion = discord.ui.TextInput(
        label="Ta suggestion",
        style=discord.TextStyle.long,
        placeholder="Décris ta suggestion en détail...",
        required=True,
        max_length=1000,
    )
    image_url = discord.ui.TextInput(
        label="🖼️ Image (optionnel)",
        placeholder="https://... (URL d'une image pour illustrer ta suggestion)",
        required=False,
    )

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)

        channel = discord.utils.get(interaction.guild.text_channels, name="suggestions")
        if not channel:
            await interaction.followup.send("❌ Salon `#suggestions` introuvable !", ephemeral=True)
            return

        embed = discord.Embed(
            title="💡 Nouvelle suggestion",
            description=self.suggestion.value,
            color=discord.Color(0x5865F2)
        )
        embed.set_author(
            name=interaction.user.name,
            icon_url=str(interaction.user.display_avatar.url)
        )
        if self.image_url.value:
            embed.set_image(url=self.image_url.value)
        embed.set_footer(text="En attente de décision...")
        embed.timestamp = discord.utils.utcnow()

        msg = await channel.send(embed=embed, view=SuggestionView())
        await msg.add_reaction("✅")
        await msg.add_reaction("❌")

        await interaction.followup.send("✅ Ta suggestion a bien été envoyée !", ephemeral=True)


@bot.tree.command(name="suggestion", description="💡 Faire une suggestion pour le serveur")
async def suggestion_cmd(interaction: discord.Interaction):
    await interaction.response.send_modal(SuggestionModal())


class SondageModal(discord.ui.Modal, title="📊 Créer un sondage"):
    question = discord.ui.TextInput(
        label="Question du sondage",
        placeholder="Ex: Quel nouveau métier voulez-vous ?",
        required=True,
        max_length=256,
    )
    choix1 = discord.ui.TextInput(label="Choix 1", placeholder="Ex: Mécanicien", required=True, max_length=100)
    choix2 = discord.ui.TextInput(label="Choix 2", placeholder="Ex: Avocat", required=True, max_length=100)
    choix3 = discord.ui.TextInput(label="Choix 3 (optionnel)", placeholder="Ex: Médecin", required=False, max_length=100)
    choix4 = discord.ui.TextInput(label="Choix 4 (optionnel)", placeholder="Ex: Policier", required=False, max_length=100)

    async def on_submit(self, interaction: discord.Interaction):
        emojis = ["1️⃣", "2️⃣", "3️⃣", "4️⃣"]
        choix = [self.choix1.value, self.choix2.value]
        if self.choix3.value:
            choix.append(self.choix3.value)
        if self.choix4.value:
            choix.append(self.choix4.value)

        description = "\n".join([f"{emojis[i]}  {c}" for i, c in enumerate(choix)])

        embed = discord.Embed(
            title=f"📊 {self.question.value}",
            description=description,
            color=discord.Color(0x5865F2)
        )
        embed.set_footer(text=f"Sondage lancé par {interaction.user.name}")
        embed.timestamp = discord.utils.utcnow()

        msg = await interaction.channel.send(embed=embed)
        for i in range(len(choix)):
            await msg.add_reaction(emojis[i])

        await interaction.response.send_message("✅ Sondage créé !", ephemeral=True)


@bot.tree.command(name="sondage", description="📊 Créer un sondage pour la communauté")
async def sondage_cmd(interaction: discord.Interaction):
    await interaction.response.send_modal(SondageModal())


spam_tracker     = defaultdict(list)
spam_warned      = defaultdict(bool)

MESSAGES_FUN = [
    "🚗 Ho ho ho {mention}, tu roules trop vite sur l'autoroute du chat !",
    "🚔 {mention} Stop ! C'est la LSPD du Discord, on t'a repéré !",
    "🌵 {mention} calme toi cowboy, t'es pas en train de fuir la police !",
    "🎮 {mention} c'est un chat Discord, pas un clavier de FiveM !",
    "🏎️ {mention} tu spam plus vite que Franklin en Infernus… STOP !",
]

@bot.event
async def on_message(message):
    if message.author.bot:
        await bot.process_commands(message)
        return

    if message.author.guild_permissions.administrator or message.author.guild_permissions.manage_messages:
        await bot.process_commands(message)
        return

    user_id = message.author.id
    now = time.time()

    spam_tracker[user_id] = [t for t in spam_tracker[user_id] if now - t < 5]
    spam_tracker[user_id].append(now)

    count = len(spam_tracker[user_id])

    if count == 5 and not spam_warned[user_id]:
        spam_warned[user_id] = True
        msg_fun = random.choice(MESSAGES_FUN).format(mention=message.author.mention)
        await message.channel.send(msg_fun, delete_after=8)

    elif count >= 10:
        spam_tracker[user_id] = []
        spam_warned[user_id] = False

        warns_db[user_id].append("Spam automatique détecté")

        try:
            await message.author.timeout(discord.utils.utcnow() + timedelta(minutes=10), reason="Spam automatique")
        except Exception:
            pass

        await message.channel.send(
            f"🔇 {message.author.mention} a reçu un **warn** et a été **mute 10 minutes** pour spam !",
            delete_after=10
        )

        try:
            dm_embed = discord.Embed(
                title="⚠️ Sanction automatique — Spam",
                description="Tu as été **warn + mute 10 minutes** pour spam sur le serveur.",
                color=discord.Color.orange()
            )
            dm_embed.add_field(name="⚠️ Warns", value=str(len(warns_db[user_id])), inline=True)
            dm_embed.set_footer(text="World RP • Anti-Spam")
            await message.author.send(embed=dm_embed)
        except Exception:
            pass

        log_channel = get_log(message.guild, "sanctions")
        if log_channel:
            try:
                buf = await generer_image_log_raison("Auto-Spam", message.author, message.guild.me, "Spam automatique détecté")
                await log_channel.send(file=discord.File(buf, filename="sanction.png"))
            except Exception as e:
                print(f"[ANTI-SPAM LOG] Erreur image : {e}")
        return

    await bot.process_commands(message)


@bot.tree.command(name="clear", description="🗑️ Supprimer des messages (admin uniquement)")
@app_commands.describe(nombre="Nombre de messages à supprimer (1-100)")
async def clear_cmd(interaction: discord.Interaction, nombre: app_commands.Range[int, 1, 100]):
    if not interaction.user.guild_permissions.administrator:
        await interaction.response.send_message("❌ Réservé aux admins !", ephemeral=True)
        return

    await interaction.response.defer(ephemeral=True)
    deleted = await interaction.channel.purge(limit=nombre)
    await interaction.followup.send(f"🗑️ **{len(deleted)}** messages supprimés !", ephemeral=True)

    log_channel = get_log(interaction.guild, "commandes")
    if log_channel:
        embed = discord.Embed(
            title="🗑️ Clear effectué",
            color=discord.Color.blurple()
        )
        embed.add_field(name="👮 Admin", value=interaction.user.mention, inline=True)
        embed.add_field(name="📍 Salon", value=interaction.channel.mention, inline=True)
        embed.add_field(name="🗑️ Messages supprimés", value=str(len(deleted)), inline=True)
        embed.timestamp = discord.utils.utcnow()
        await log_channel.send(embed=embed)


warns_db = defaultdict(list)

def get_niveau_staff(member: discord.Member):
    if member.guild_permissions.administrator:
        return "admin"
    for role in member.roles:
        if role.name.lower() in ["modérateur", "moderateur", "modo", "mod"]:
            return "modo"
        if role.name.lower() in ["helper", "helpeur", "aide"]:
            return "helper"
    return None


class StaffPanel(discord.ui.View):
    def __init__(self, target: discord.Member, niveau: str):
        super().__init__(timeout=60)
        self.target = target
        self.niveau = niveau

        if niveau == "helper":
            self.ban_btn.disabled = True
            self.kick_btn.disabled = True
            self.mute_btn.disabled = True
            self.unmute_btn.disabled = True
            self.unban_btn.disabled = True
        elif niveau == "modo":
            self.ban_btn.disabled = True
            self.unban_btn.disabled = True

    @discord.ui.button(label="Ban", style=discord.ButtonStyle.red, emoji="🔨", row=0)
    async def ban_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(RaisonModal("Ban", self.target, self))

    @discord.ui.button(label="Kick", style=discord.ButtonStyle.red, emoji="👢", row=0)
    async def kick_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(RaisonModal("Kick", self.target, self))

    @discord.ui.button(label="Mute 10min", style=discord.ButtonStyle.grey, emoji="🔇", row=0)
    async def mute_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(RaisonModal("Mute", self.target, self))

    @discord.ui.button(label="Unmute", style=discord.ButtonStyle.green, emoji="🔊", row=0)
    async def unmute_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(RaisonModal("Unmute", self.target, self))

    @discord.ui.button(label="Warn", style=discord.ButtonStyle.blurple, emoji="⚠️", row=1)
    async def warn_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(RaisonModal("Warn", self.target, self))

    @discord.ui.button(label="Unwarn", style=discord.ButtonStyle.green, emoji="🗑️", row=1)
    async def unwarn_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if warns_db[self.target.id]:
            removed = warns_db[self.target.id].pop()
            await interaction.response.defer(ephemeral=True)
            await interaction.followup.send(f"✅ Dernier warn de **{self.target.name}** retiré.", ephemeral=True)
            await self.log_sanction(interaction.guild, "Unwarn", interaction.user, self.target, f"Warn retiré : {removed}")
        else:
            await interaction.response.send_message(f"✅ **{self.target.name}** n'a aucun warn.", ephemeral=True)

    @discord.ui.button(label="Voir warns", style=discord.ButtonStyle.grey, emoji="📋", row=1)
    async def voir_warns_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        w = warns_db[self.target.id]
        if not w:
            await interaction.response.send_message(f"✅ **{self.target.name}** n'a aucun warn.", ephemeral=True)
        else:
            liste = "\n".join([f"**{i+1}.** {r}" for i, r in enumerate(w)])
            await interaction.response.send_message(
                f"⚠️ **Warns de {self.target.name}** ({len(w)}) :\n{liste}", ephemeral=True
            )

    @discord.ui.button(label="Unban", style=discord.ButtonStyle.green, emoji="✅", row=2)
    async def unban_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(RaisonModal("Unban", self.target, self))

    @discord.ui.button(label="Mute Vocal", style=discord.ButtonStyle.blurple, emoji="🎙️", row=2)
    async def vocmute_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.niveau not in ("admin", "modo"):
            await interaction.response.send_message("❌ Permission insuffisante !", ephemeral=True)
            return
        await interaction.response.send_modal(RaisonModal("VocMute", self.target, self))

    @discord.ui.button(label="Unmute Vocal", style=discord.ButtonStyle.green, emoji="🎤", row=2)
    async def vocunmute_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.niveau not in ("admin", "modo"):
            await interaction.response.send_message("❌ Permission insuffisante !", ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True)
        await self.target.edit(mute=False, reason="Unmute vocal par staff")
        await interaction.followup.send(f"🎤 **{self.target.name}** a été unmute en vocal.", ephemeral=True)
        await self.log_sanction(interaction.guild, "VocUnmute", interaction.user, self.target, "Unmute vocal")
        try:
            buf = await generer_image_log_raison("VocUnmute", self.target, interaction.user, "Unmute vocal")
            dm_embed = discord.Embed(title="🎤 Tu as été unmute en vocal", description="Tu peux de nouveau parler dans les salons vocaux.", color=discord.Color.green())
            dm_embed.add_field(name="👮 Par", value=interaction.user.name, inline=True)
            dm_embed.add_field(name="🏠 Serveur", value=interaction.guild.name, inline=True)
            dm_embed.set_footer(text="World RP • Modération")
            dm_embed.timestamp = discord.utils.utcnow()
            await self.target.send(file=discord.File(buf, filename="sanction.png"), embed=dm_embed)
        except discord.Forbidden:
            pass
        except Exception as e:
            print(f"Erreur DM VocUnmute : {e}")

    async def log_sanction(self, guild, action, auteur, cible, raison):
        if action in ("Ban", "Unban"):
            channel = get_log(guild, "bans")
        elif action == "Kick":
            channel = get_log(guild, "kick")
        elif action in ("Warn", "Unwarn"):
            channel = get_log(guild, "warns")
        else:
            channel = get_log(guild, "sanctions")

        staff_channel = get_log(guild, "staff")
        if not channel and not staff_channel:
            return

        try:
            if channel:
                buf = await generer_image_log_raison(action, cible, auteur, raison)
                await channel.send(file=discord.File(buf, filename="sanction.png"))
            if staff_channel and staff_channel != channel:
                buf2 = await generer_image_log_raison(action, cible, auteur, raison)
                await staff_channel.send(file=discord.File(buf2, filename="sanction.png"))
        except Exception as e:
            print(f"[LOG_SANCTION] Erreur : {e}")


class RaisonModal(discord.ui.Modal):
    def __init__(self, action: str, target: discord.Member, panel: StaffPanel):
        super().__init__(title=f"{action} — {target.name}")
        self.action = action
        self.target = target
        self.panel = panel
        self.raison = discord.ui.TextInput(
            label="Raison",
            placeholder="Ex: Spam, Non-respect des règles...",
            required=False,
            max_length=500
        )
        self.add_item(self.raison)

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)

        raison = self.raison.value or "Aucune raison précisée"
        target = self.target
        action = self.action

        try:
            if action == "Ban":
                await target.ban(reason=raison)
                msg = f"🔨 **{target.name}** a été banni."
            elif action == "Kick":
                await target.kick(reason=raison)
                msg = f"👢 **{target.name}** a été expulsé."
            elif action == "Mute":
                until = discord.utils.utcnow() + timedelta(minutes=10)
                await target.timeout(until, reason=raison)
                msg = f"🔇 **{target.name}** a été mute 10 minutes."
            elif action == "Unmute":
                await target.timeout(None, reason=raison)
                msg = f"🔊 **{target.name}** a été unmute."
            elif action == "Warn":
                warns_db[target.id].append(raison)
                msg = f"⚠️ **{target.name}** a reçu un warn ({len(warns_db[target.id])} au total)."
            elif action == "Unban":
                await interaction.guild.unban(target, reason=raison)
                msg = f"✅ **{target.name}** a été débanni."
            elif action == "VocMute":
                await target.edit(mute=True, reason=raison)
                msg = f"🎙️ **{target.name}** a été mute en vocal."
            else:
                msg = "Action inconnue."

            await interaction.followup.send(msg, ephemeral=True)

            await self.panel.log_sanction(interaction.guild, action, interaction.user, target, raison)

            messages_dm = {
                "Ban":    ("⛔ Tu as été banni",             "Tu ne peux plus rejoindre le serveur.",               discord.Color.red()),
                "Kick":   ("👢 Tu as été expulsé",           "Tu peux revenir avec une invitation.",                discord.Color.orange()),
                "Mute":   ("🔇 Tu as été mute 10min",        "Tu ne peux plus envoyer de messages.",                discord.Color.gold()),
                "Unmute": ("🔊 Tu as été unmute",            "Tu peux de nouveau envoyer des messages.",            discord.Color.green()),
                "Warn":   ("⚠️ Tu as reçu un avertissement", f"Nombre de warns : **{len(warns_db[target.id])}**",  discord.Color.yellow()),
                "Unban":  ("✅ Tu as été débanni",           "Tu peux rejoindre le serveur de nouveau.",            discord.Color.green()),
                "VocMute":  ("🎙️ Tu as été mute en vocal",   "Tu ne peux plus parler dans les salons vocaux.",    discord.Color.purple()),
                "VocUnmute":("🎤 Tu as été unmute en vocal",  "Tu peux de nouveau parler dans les salons vocaux.", discord.Color.green()),
            }
            if action in messages_dm:
                titre_dm, desc_dm, couleur_dm = messages_dm[action]
                try:
                    buf = await generer_image_log_raison(action, target, interaction.user, raison)
                    dm_embed = discord.Embed(title=titre_dm, description=desc_dm, color=couleur_dm)
                    dm_embed.add_field(name="📋 Raison", value=raison, inline=False)
                    dm_embed.add_field(name="👮 Par", value=interaction.user.name, inline=True)
                    dm_embed.add_field(name="🏠 Serveur", value=interaction.guild.name, inline=True)
                    dm_embed.set_footer(text="World RP • Modération")
                    dm_embed.timestamp = discord.utils.utcnow()
                    await target.send(file=discord.File(buf, filename="sanction.png"), embed=dm_embed)
                except discord.Forbidden:
                    pass
                except Exception as e:
                    print(f"Erreur DM sanction : {e}")

        except discord.Forbidden:
            await interaction.followup.send("❌ Je n'ai pas les permissions pour faire ça !", ephemeral=True)
        except Exception as e:
            await interaction.followup.send(f"❌ Erreur : `{e}`", ephemeral=True)


@bot.tree.command(name="staff", description="🛡️ Panel de modération staff")
@app_commands.describe(membre="Le membre à modérer")
async def staff_cmd(interaction: discord.Interaction, membre: discord.Member):
    niveau = get_niveau_staff(interaction.user)
    if not niveau:
        await interaction.response.send_message("❌ Tu n'as pas accès au panel staff !", ephemeral=True)
        return

    embed = discord.Embed(
        title=f"🛡️ Panel Staff — {membre.name}",
        color=discord.Color.blurple()
    )
    embed.set_thumbnail(url=str(membre.display_avatar.url))
    embed.add_field(name="👤 Membre", value=f"{membre.mention}", inline=True)
    embed.add_field(name="📅 Arrivée", value=f"<t:{int(membre.joined_at.timestamp())}:R>", inline=True)
    embed.add_field(name="⚠️ Warns", value=str(len(warns_db[membre.id])), inline=True)

    acces = {"admin": "✅ Toutes les actions", "modo": "🔇 Mute, Warn, Voir warns, Kick", "helper": "⚠️ Warn, Voir warns"}
    embed.add_field(name="🔑 Ton accès", value=acces[niveau], inline=False)
    embed.timestamp = discord.utils.utcnow()

    view = StaffPanel(target=membre, niveau=niveau)
    await interaction.response.send_message(embed=embed, view=view, ephemeral=True)


class PatchNotesModal(discord.ui.Modal, title="📋 Publier un Patch Notes"):
    version = discord.ui.TextInput(
        label="Version",
        placeholder="Ex: 1.4.2",
        required=True,
        max_length=20,
    )
    titre = discord.ui.TextInput(
        label="Titre de la mise à jour",
        placeholder="Ex: Mise à jour économie & métiers",
        required=True,
        max_length=100,
    )
    contenu = discord.ui.TextInput(
        label="Contenu (utilise • pour les points)",
        style=discord.TextStyle.long,
        placeholder="• Ajout du métier boulanger\n• Fix du bug garage\n• Amélioration des performances",
        required=True,
        max_length=2000,
    )
    image_url = discord.ui.TextInput(
        label="🖼️ Image (optionnel)",
        placeholder="https://... URL d'une image pour illustrer la MAJ",
        required=False,
    )

    async def on_submit(self, interaction: discord.Interaction):
        if not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message("❌ Réservé aux admins !", ephemeral=True)
            return

        await interaction.response.defer(ephemeral=True)

        channel = discord.utils.get(interaction.guild.text_channels, name="📝・p𝖺𝗍𝖼𝗁-n𝗈𝗍𝖾𝗌")
        if not channel:
            await interaction.followup.send("❌ Salon `📝・p𝖺𝗍𝖼𝗁-n𝗈𝗍𝖾𝗌` introuvable !", ephemeral=True)
            return

        embed = discord.Embed(
            title=f"🔧 Patch Notes — v{self.version.value}",
            description=f"**{self.titre.value}**\n\n{self.contenu.value}",
            color=discord.Color(0xF1C40F)
        )
        embed.set_author(
            name=f"Publié par {interaction.user.name}",
            icon_url=str(interaction.user.display_avatar.url)
        )
        if self.image_url.value:
            embed.set_image(url=self.image_url.value)
        embed.set_footer(text=f"World RP • v{self.version.value}")
        embed.timestamp = discord.utils.utcnow()

        await channel.send("@everyone", embed=embed)
        await interaction.followup.send(f"✅ Patch notes v{self.version.value} publié dans {channel.mention} !", ephemeral=True)


@bot.tree.command(name="patchnotes", description="📋 Publier un patch notes (admin uniquement)")
async def patchnotes_cmd(interaction: discord.Interaction):
    if not interaction.user.guild_permissions.administrator:
        await interaction.response.send_message("❌ Réservé aux admins !", ephemeral=True)
        return
    await interaction.response.send_modal(PatchNotesModal())


raid_tracker = []
raid_actif   = False

def generer_captcha_image(code: str) -> io.BytesIO:
    fond = Image.open("logs.png").convert("RGBA")

    overlay = Image.new("RGBA", fond.size, (0, 0, 0, 160))
    fond = Image.alpha_composite(fond, overlay).convert("RGB")
    draw = ImageDraw.Draw(fond)

    font_big   = ImageFont.truetype("AlfaSlabOne-Regular.ttf", 110)
    font_small = ImageFont.truetype("AlfaSlabOne-Regular.ttf", 36)
    font_titre = ImageFont.truetype("AlfaSlabOne-Regular.ttf", 52)

    titre = "VÉRIFICATION HUMAINE"
    bbox_t = draw.textbbox((0,0), titre, font=font_titre)
    draw.text(((1536-(bbox_t[2]-bbox_t[0]))//2, 80), titre, font=font_titre, fill=(255, 200, 0))

    sub = "Tape le code ci-dessous pour accéder au serveur"
    bbox_s = draw.textbbox((0,0), sub, font=font_small)
    draw.text(((1536-(bbox_s[2]-bbox_s[0]))//2, 165), sub, font=font_small, fill=(200, 200, 200))

    draw.rectangle((268, 360, 1268, 580), fill=(20, 20, 20), outline=(180, 80, 255), width=4)

    x_start = 310
    colors = [(255,80,80),(255,180,0),(80,255,80),(80,180,255),(255,80,255),(255,255,80)]
    for i, char in enumerate(code):
        offset_y = random.randint(-15, 15)
        color = colors[i % len(colors)]
        draw.text((x_start + i * 155, 390 + offset_y), char, font=font_big, fill=color)

    for _ in range(400):
        x = random.randint(268, 1268)
        y = random.randint(360, 580)
        r = random.randint(1, 3)
        draw.ellipse((x-r, y-r, x+r, y+r), fill=(random.randint(100,255), random.randint(100,255), random.randint(100,255)))

    for _ in range(8):
        x1, y1 = random.randint(268, 1268), random.randint(360, 580)
        x2, y2 = random.randint(268, 1268), random.randint(360, 580)
        draw.line([(x1,y1),(x2,y2)], fill=(random.randint(80,180), random.randint(80,180), random.randint(80,180)), width=2)

    msg = "⚠️  3 tentatives maximum  •  Sensible à la casse"
    bbox_m = draw.textbbox((0,0), msg, font=font_small)
    draw.text(((1536-(bbox_m[2]-bbox_m[0]))//2, 640), msg, font=font_small, fill=(160, 160, 160))

    buf = io.BytesIO()
    fond.save(buf, format="PNG")
    buf.seek(0)
    return buf


class CaptchaModal(discord.ui.Modal, title="🔐 Vérification Captcha"):
    code_saisi = discord.ui.TextInput(
        label="Entre le code affiché sur l'image",
        placeholder="Ex: A3K9FX",
        required=True,
        max_length=6,
        min_length=6,
    )

    def __init__(self, member_id: int):
        super().__init__()
        self.member_id = member_id

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)

        data = captcha_db.get(self.member_id)
        if not data:
            await interaction.followup.send("❌ Ton captcha a expiré. Contacte un staff.", ephemeral=True)
            return

        data["attempts"] += 1
        saisi = self.code_saisi.value.upper().strip()

        if saisi == data["code"]:
            guild = bot.get_guild(data["guild_id"])
            member = guild.get_member(self.member_id) if guild else None
            if member:
                role = guild.get_role(VERIFIED_ROLE_ID)
                if role:
                    await member.add_roles(role, reason="Captcha validé")
            captcha_db.pop(self.member_id, None)
            await interaction.followup.send(
                "✅ **Vérification réussie !** Tu as maintenant accès au serveur. Bienvenue ! 🎉",
                ephemeral=True
            )
        elif data["attempts"] >= 3:
            captcha_db.pop(self.member_id, None)
            await interaction.followup.send(
                "❌ **3 tentatives échouées.**\nTu n'as plus accès au serveur. Contacte un staff pour débloquer ton compte.",
                ephemeral=True
            )
        else:
            restantes = 3 - data["attempts"]
            await interaction.followup.send(
                f"❌ Code incorrect ! Il te reste **{restantes} tentative(s)**.",
                ephemeral=True
            )


class CaptchaView(discord.ui.View):
    def __init__(self, member_id: int):
        super().__init__(timeout=None)
        self.member_id = member_id

    @discord.ui.button(label="✅ Entrer le code", style=discord.ButtonStyle.green, emoji="🔐")
    async def entrer_code(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(CaptchaModal(self.member_id))


@bot.event
async def on_member_join(member):
    global raid_actif

    now = time.time()
    raid_tracker.append(now)

    raid_tracker[:] = [t for t in raid_tracker if now - t < 10]

    if len(raid_tracker) >= 8 and not raid_actif:
        raid_actif = True

        for channel in member.guild.text_channels:
            try:
                overwrite = channel.overwrites_for(member.guild.default_role)
                overwrite.send_messages = False
                await channel.set_permissions(member.guild.default_role, overwrite=overwrite)
            except Exception:
                pass

        for ch in member.guild.text_channels:
            if ch.permissions_for(member.guild.me).send_messages:
                embed = discord.Embed(
                    title="🚨 RAID DÉTECTÉ — Serveur verrouillé !",
                    description=f"**{len(raid_tracker)} membres** ont rejoint en moins de **10 secondes** !\n\nTous les salons ont été **verrouillés**.\nUtilise `/delock` pour déverrouiller le serveur.",
                    color=discord.Color.red()
                )
                embed.timestamp = discord.utils.utcnow()
                admins = [m for m in member.guild.members if m.guild_permissions.administrator and not m.bot]
                mentions = " ".join([a.mention for a in admins[:5]])
                await ch.send(content=f"🚨 {mentions}", embed=embed)
                break

    log_arr = get_log(member.guild, "arrivées")
    if log_arr:
        embed_arr = discord.Embed(
            title="📥 Nouveau membre",
            description=f"{member.mention} a rejoint le serveur !",
            color=discord.Color.green()
        )
        embed_arr.set_thumbnail(url=str(member.display_avatar.url))
        embed_arr.add_field(name="📅 Compte créé", value=f"<t:{int(member.created_at.timestamp())}:R>", inline=True)
        embed_arr.add_field(name="👥 Membres total", value=str(member.guild.member_count), inline=True)
        embed_arr.timestamp = discord.utils.utcnow()
        await log_arr.send(embed=embed_arr)

    channel = discord.utils.get(member.guild.text_channels, name="👋🏼・𝖡𝗂𝖾𝗇𝗏𝖾𝗇𝗎𝖾")
    if not channel:
        return

    async with aiohttp.ClientSession() as session:
        async with session.get(str(member.display_avatar.url)) as resp:
            avatar_data = await resp.read()

    fond = Image.open("fond.png").convert("RGB").resize((800, 300))
    draw = ImageDraw.Draw(fond)

    avatar_size = 150
    avatar_x = (800 - avatar_size) // 2
    avatar_y = (300 - avatar_size) // 2
    avatar = Image.open(io.BytesIO(avatar_data)).convert("RGBA").resize((avatar_size, avatar_size))
    mask = Image.new("L", (avatar_size, avatar_size), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, avatar_size, avatar_size), fill=255)
    fond.paste(avatar, (avatar_x, avatar_y), mask)

    font_nom = ImageFont.truetype("Pricedown Bl.otf", 42)
    texte_nom = member.name
    bbox = draw.textbbox((0, 0), texte_nom, font=font_nom)
    text_w = bbox[2] - bbox[0]
    text_x = (800 - text_w) // 2
    text_y = avatar_y + avatar_size + 8
    draw.text((text_x, text_y), texte_nom, font=font_nom, fill=(255, 255, 255))

    font_date = ImageFont.truetype("Pricedown Bl.otf", 22)
    now_dt = datetime.now()
    texte_date = now_dt.strftime("%d/%m/%Y")
    texte_heure = now_dt.strftime("%H:%M")
    bbox_d = draw.textbbox((0, 0), texte_date, font=font_date)
    bbox_h = draw.textbbox((0, 0), texte_heure, font=font_date)
    draw.text((800 - (bbox_d[2] - bbox_d[0]) - 12, 230), texte_date, font=font_date, fill=(255, 255, 255))
    draw.text((800 - (bbox_h[2] - bbox_h[0]) - 12, 258), texte_heure, font=font_date, fill=(200, 200, 200))

    buffer = io.BytesIO()
    fond.save(buffer, format="PNG")
    buffer.seek(0)
    await channel.send(file=discord.File(buffer, filename="bienvenue.png"))

    code = ''.join(random.choices(string.ascii_uppercase + string.digits, k=6))
    captcha_db[member.id] = {
        "code":     code,
        "guild_id": member.guild.id,
        "attempts": 0,
    }
    try:
        img_buf = generer_captcha_image(code)
        embed_cap = discord.Embed(
            title="🔐 Vérification — World RP V2",
            description=(
                f"Bonjour **{member.name}** ! 👋\n\n"
                f"Pour accéder au serveur **{member.guild.name}**, tape le code affiché sur l'image.\n\n"
                f"⚠️ Tu as **3 tentatives** maximum.\n"
                f"🔡 Le code est **sensible à la casse**."
            ),
            color=discord.Color.purple()
        )
        embed_cap.set_footer(text="World RP V2 • Système anti-bot")
        embed_cap.timestamp = discord.utils.utcnow()
        await member.send(
            file=discord.File(img_buf, filename="captcha.png"),
            embed=embed_cap,
            view=CaptchaView(member.id)
        )
    except discord.Forbidden:
        if channel:
            await channel.send(
                f"{member.mention} ⚠️ Tes DMs sont fermés ! Active-les pour recevoir ton captcha et accéder au serveur.",
                delete_after=60
            )


@bot.tree.command(name="delock", description="🔓 Déverrouiller le serveur après un raid (admin)")
async def delock_cmd(interaction: discord.Interaction):
    global raid_actif

    if not interaction.user.guild_permissions.administrator:
        await interaction.response.send_message("❌ Réservé aux admins !", ephemeral=True)
        return

    await interaction.response.defer(ephemeral=True)

    for channel in interaction.guild.text_channels:
        try:
            overwrite = channel.overwrites_for(interaction.guild.default_role)
            overwrite.send_messages = None
            await channel.set_permissions(interaction.guild.default_role, overwrite=overwrite)
        except Exception:
            pass

    raid_actif = False
    raid_tracker.clear()

    embed = discord.Embed(
        title="✅ Serveur déverrouillé !",
        description="Tous les salons sont de nouveau accessibles.",
        color=discord.Color.green()
    )
    embed.timestamp = discord.utils.utcnow()

    for ch in interaction.guild.text_channels:
        if ch.permissions_for(interaction.guild.me).send_messages:
            await ch.send(embed=embed)
            break

    await interaction.followup.send("✅ Serveur déverrouillé avec succès !", ephemeral=True)


@bot.event
async def on_voice_state_update(member, before, after):
    channel = get_log(member.guild, "vocal")
    if not channel:
        return

    if before.channel is None and after.channel is not None:
        embed = discord.Embed(description=f"🔊 {member.mention} a rejoint **{after.channel.name}**", color=discord.Color.green())
    elif before.channel is not None and after.channel is None:
        embed = discord.Embed(description=f"🔇 {member.mention} a quitté **{before.channel.name}**", color=discord.Color.red())
    elif before.channel != after.channel:
        embed = discord.Embed(description=f"🔀 {member.mention} a changé : **{before.channel.name}** → **{after.channel.name}**", color=discord.Color.orange())
    else:
        return

    embed.set_author(name=member.name, icon_url=str(member.display_avatar.url))
    embed.timestamp = discord.utils.utcnow()
    await channel.send(embed=embed)


@bot.event
async def on_message_edit(before, after):
    if before.author.bot or before.content == after.content:
        return
    channel = get_log(before.guild, "messages")
    if not channel:
        return

    embed = discord.Embed(title="✏️ Message modifié", color=discord.Color.orange())
    embed.set_author(name=before.author.name, icon_url=str(before.author.display_avatar.url))
    embed.add_field(name="Avant", value=before.content[:500] or "*vide*", inline=False)
    embed.add_field(name="Après", value=after.content[:500] or "*vide*", inline=False)
    embed.add_field(name="📍 Salon", value=before.channel.mention, inline=True)
    embed.add_field(name="🔗 Lien", value=f"[Voir le message]({after.jump_url})", inline=True)
    embed.timestamp = discord.utils.utcnow()
    await channel.send(embed=embed)


@bot.event
async def on_message_delete(message):
    if message.author.bot:
        return
    channel = get_log(message.guild, "messages")
    if not channel:
        return

    embed = discord.Embed(title="🗑️ Message supprimé", color=discord.Color.red())
    embed.set_author(name=message.author.name, icon_url=str(message.author.display_avatar.url))
    embed.add_field(name="Contenu", value=message.content[:500] or "*vide*", inline=False)
    embed.add_field(name="📍 Salon", value=message.channel.mention, inline=True)
    embed.timestamp = discord.utils.utcnow()
    await channel.send(embed=embed)


@bot.event
async def on_member_update(before, after):
    if before.roles == after.roles:
        return
    channel = get_log(before.guild, "roles")
    if not channel:
        return

    added   = [r for r in after.roles  if r not in before.roles]
    removed = [r for r in before.roles if r not in after.roles]

    if not added and not removed:
        return

    embed = discord.Embed(title="🎭 Changement de rôle", color=discord.Color.blurple())
    embed.set_author(name=before.name, icon_url=str(before.display_avatar.url))
    if added:
        embed.add_field(name="✅ Rôle(s) ajouté(s)", value=" ".join([r.mention for r in added]), inline=False)
    if removed:
        embed.add_field(name="❌ Rôle(s) retiré(s)", value=" ".join([r.mention for r in removed]), inline=False)
    embed.timestamp = discord.utils.utcnow()
    await channel.send(embed=embed)


@bot.tree.command(name="teststatut", description="🔧 Teste la connexion au serveur FiveM (admin)")
async def teststatut_cmd(interaction: discord.Interaction):
    if not interaction.user.guild_permissions.administrator:
        await interaction.response.send_message("❌ Réservé aux admins !", ephemeral=True)
        return

    await interaction.response.defer(ephemeral=True)

    server = os.getenv("FIVEM_SERVER", "").strip().replace("http://", "").replace("https://", "")
    url = f"http://{server}/info.json"

    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url, timeout=aiohttp.ClientTimeout(total=10)) as resp:
                status_code = resp.status
                if resp.status == 200:
                    data = await resp.json(content_type=None)
                    nom = data.get("vars", {}).get("sv_projectName", "?")
                    async with session.get(f"http://{server}/players.json", timeout=aiohttp.ClientTimeout(total=10)) as r2:
                        players = await r2.json(content_type=None)
                    result = f"✅ **Connexion réussie !**\n🌐 IP : `{server}`\n📡 HTTP : `{status_code}`\n🏷️ Nom : `{nom}`\n👥 Joueurs : `{len(players)}`"
                else:
                    result = f"⚠️ **Réponse inattendue**\n🌐 IP : `{server}`\n📡 HTTP : `{status_code}`"
    except Exception as e:
        result = f"❌ **Erreur de connexion !**\n🌐 IP testée : `{server}`\n🔴 Erreur : `{e}`\n\n**Vérifie que FIVEM_SERVER dans `.env` est bien au format `IP:PORT`**"

    channel = interaction.guild.get_channel(1472268063784177819)
    if channel:
        await channel.send(f"🔧 **Test bot** — {result}")
        result += f"\n\n✅ Message envoyé dans {channel.mention}"
    else:
        result += "\n\n❌ Salon statut introuvable (ID: 1472268063784177819)"

    await interaction.followup.send(result, ephemeral=True)


@bot.event
async def on_ready():
    bot.add_view(SuggestionView())
    bot.add_view(StatutView())
    await bot.tree.sync()
    check_serveur.start()
    await bot.change_presence(
        status=discord.Status.online,
        activity=discord.Activity(type=discord.ActivityType.watching, name="Démarrage... 🔄")
    )
    print(f"✅ Bot connecté en tant que {bot.user}")

keep_alive()  
bot.run(os.getenv("TOKEN"))