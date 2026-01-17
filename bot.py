import discord
from discord import app_commands
from discord.ext import commands, tasks
import datetime
import asyncio
import os

# --- INTERFACE DO TICKET (BOTÃO ABRIR) ---
class TicketPanelView(discord.ui.View):
    def __init__(self, bot_ref, mensagem, gif_url):
        super().__init__(timeout=None)
        self.bot = bot_ref
        self.mensagem = mensagem
        self.gif_url = gif_url

    @discord.ui.button(label="📩 ABRIR TICKET", style=discord.ButtonStyle.success, custom_id="abrir_ticket")
    async def abrir_ticket(self, interaction: discord.Interaction, button: discord.ui.Button):
        categoria_id = self.bot.config.get("categoria_ticket")
        if not categoria_id:
            return await interaction.response.send_message("❌ O sistema de tickets não foi configurado pelo dono.", ephemeral=True)

        guild = interaction.guild
        categoria = guild.get_channel(categoria_id)
        
        # Criar canal de ticket privado
        overwrites = {
            guild.default_role: discord.PermissionOverwrite(read_messages=False),
            interaction.user: discord.PermissionOverwrite(read_messages=True, send_messages=True),
            guild.me: discord.PermissionOverwrite(read_messages=True, send_messages=True)
        }
        
        # Adiciona o cargo Owner se estiver configurado
        role_id = self.bot.config.get("role_owner")
        if role_id:
            role = guild.get_role(role_id)
            if role: overwrites[role] = discord.PermissionOverwrite(read_messages=True, send_messages=True)

        canal = await guild.create_text_channel(f"ticket-{interaction.user.name}", category=categoria, overwrites=overwrites)
        
        await interaction.response.send_message(f"✅ Seu ticket foi aberto em {canal.mention}", ephemeral=True)
        await canal.send(f"Bem-vindo {interaction.user.mention}! Aguarde um atendente.\n{self.gif_url}")

# --- VIEW DO CLIENTE (MESMA DO ANTERIOR) ---
class ClienteView(discord.ui.View):
    def __init__(self, expira_em, nome_cliente, bot_ref):
        super().__init__(timeout=None)
        self.expira_em = expira_em
        self.nome_cliente = nome_cliente
        self.bot = bot_ref

    @discord.ui.button(label="🔍 Verificar Data", style=discord.ButtonStyle.secondary, custom_id="ver_data")
    async def ver_data(self, interaction: discord.Interaction, button: discord.ui.Button):
        tempo_restante = self.expira_em - datetime.datetime.now()
        dias = max(0, tempo_restante.days)
        horas, _ = divmod(tempo_restante.seconds, 3600)
        await interaction.response.send_message(f"📅 Vencimento: `{self.expira_em.strftime('%d/%m/%Y')}`\n⏳ Restam: `{dias} dias e {horas}h`", ephemeral=True)

    @discord.ui.button(label="❌ Excluir Cliente", style=discord.ButtonStyle.danger, custom_id="excluir_cliente")
    async def excluir(self, interaction: discord.Interaction, button: discord.ui.Button):
        role_id = self.bot.config.get("role_owner")
        is_staff = any(r.id == role_id for r in interaction.user.roles) if role_id else False
        if is_staff or interaction.user.id == interaction.guild.owner_id:
            await interaction.response.send_message("🚨 Apagando canal...")
            await asyncio.sleep(2)
            await interaction.channel.delete()
        else:
            await interaction.response.send_message("⛔ Sem permissão.", ephemeral=True)

class MyBot(commands.Bot):
    def __init__(self):
        intents = discord.Intents.default()
        intents.members = True
        super().__init__(command_prefix="!", intents=intents)
        self.config = {
            "role_owner": None, 
            "categoria_id": None, 
            "categoria_ticket": None,
            "ticket_msg": "Clique no botão para abrir um ticket!",
            "ticket_gif": ""
        }
        self.clientes_ativos = {}

    async def setup_hook(self):
        await self.tree.sync()
        self.checar_vencimento.start()

    @tasks.loop(minutes=30)
    async def checar_vencimento(self):
        agora = datetime.datetime.now()
        for canal_id, info in list(self.clientes_ativos.items()):
            if agora >= info["expira_em"]:
                canal = self.get_channel(canal_id)
                role = canal.guild.get_role(self.config["role_owner"]) if canal and self.config["role_owner"] else None
                if canal and role:
                    await canal.send(f"⚠️ {role.mention} **KEY EXPIRADA** de {info['mention']}!")
                    del self.clientes_ativos[canal_id]

bot = MyBot()

# --- COMANDOS DE DONO ---

@bot.tree.command(name="config-carrinho-ticket", description="[DONO] Define a categoria onde os tickets serão abertos")
async def config_carrinho(interaction: discord.Interaction, categoria: discord.CategoryChannel):
    if interaction.user.id != interaction.guild.owner_id:
        return await interaction.response.send_message("❌ Apenas o dono pode usar isso.", ephemeral=True)
    bot.config["categoria_ticket"] = categoria.id
    await interaction.response.send_message(f"✅ Categoria de tickets: **{categoria.name}**", ephemeral=True)

@bot.tree.command(name="criar-ticket", description="[DONO] Configura o conteúdo do painel de ticket")
async def criar_ticket(interaction: discord.Interaction, gif_url: str, mensagem: str):
    if interaction.user.id != interaction.guild.owner_id:
        return await interaction.response.send_message("❌ Apenas o dono pode usar isso.", ephemeral=True)
    bot.config["ticket_gif"] = gif_url
    bot.config["ticket_msg"] = mensagem
    await interaction.response.send_message("✅ Configuração de ticket salva!", ephemeral=True)

@bot.tree.command(name="enviar-painel-ticket", description="[DONO] Envia o painel de ticket neste canal")
async def enviar_painel(interaction: discord.Interaction):
    if interaction.user.id != interaction.guild.owner_id:
        return await interaction.response.send_message("❌ Apenas o dono pode usar isso.", ephemeral=True)
    
    embed = discord.Embed(
        title="🎫 SUPORTE E VENDAS",
        description=bot.config["ticket_msg"],
        color=0x3498db
    )
    if bot.config["ticket_gif"]:
        embed.set_image(url=bot.config["ticket_gif"])
    
    view = TicketPanelView(bot, bot.config["ticket_msg"], bot.config["ticket_gif"])
    await interaction.channel.send(embed=embed, view=view)
    await interaction.response.send_message("✅ Painel enviado!", ephemeral=True)

# COMANDOS ANTERIORES (CONFIG-OWNER E NOVO-CLIENTE)
@bot.tree.command(name="config-owner", description="[DONO] Configura o cargo staff e categoria de clientes")
async def config_owner(interaction: discord.Interaction, cargo: discord.Role, categoria_clientes: discord.CategoryChannel):
    if interaction.user.id != interaction.guild.owner_id:
        return await interaction.response.send_message("❌ Apenas o dono pode usar isso.", ephemeral=True)
    bot.config["role_owner"] = cargo.id
    bot.config["categoria_id"] = categoria_clientes.id
    await interaction.response.send_message(f"✅ Configurado!", ephemeral=True)

@bot.tree.command(name="novo-cliente", description="[OWNER] Registra cliente no carrinho")
async def novo_cliente(interaction: discord.Interaction, cliente: discord.Member, celular: str, dias: int):
    role_id = bot.config.get("role_owner")
    is_staff = any(r.id == role_id for r in interaction.user.roles) if role_id else False
    if not is_staff and interaction.user.id != interaction.guild.owner_id:
        return await interaction.response.send_message("❌ Sem permissão.", ephemeral=True)

    guild = interaction.guild
    categoria = bot.get_channel(bot.config["categoria_id"])
    overwrites = {
        guild.default_role: discord.PermissionOverwrite(read_messages=False),
        cliente: discord.PermissionOverwrite(read_messages=True, send_messages=False, create_public_threads=False, create_private_threads=False), 
        guild.get_role(role_id): discord.PermissionOverwrite(read_messages=True, send_messages=True)
    }
    canal = await guild.create_text_channel(f"🛒┃{cliente.name}", category=categoria, overwrites=overwrites)
    expira = datetime.datetime.now() + datetime.timedelta(days=dias)
    bot.clientes_ativos[canal.id] = {"expira_em": expira, "mention": cliente.mention}
    
    embed = discord.Embed(title="💳 CARRINHO DE CLIENTE", color=0x2ecc71)
    embed.add_field(name="👤 Cliente", value=cliente.mention)
    embed.add_field(name="📱 Celular", value=f"`{celular}`")
    embed.add_field(name="📅 Validade", value=f"`{dias} dias`")
    
    view = ClienteView(expira, cliente.name, bot)
    await canal.send(embed=embed, view=view)
    await interaction.response.send_message(f"✅ Criado!", ephemeral=True)

TOKEN = os.getenv('DISCORD_TOKEN')
bot.run(TOKEN)