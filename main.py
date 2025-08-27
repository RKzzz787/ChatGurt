import discord
from discord.ext import commands
from discord import app_commands
from groq import Groq
import random
import asyncio
import time
import json
import os
from typing import List, Dict, Optional
import sqlite3
import re
from collections import Counter

class ChatGurt(commands.Bot):
    def __init__(self, api_keys: List[str], discord_token: str):
        # Configurar intents
        intents = discord.Intents.default()
        intents.message_content = True
        intents.guilds = True
        
        super().__init__(
            command_prefix='c.',
            intents=intents,
            help_command=None,
            case_insensitive=True
        )
        
        self.api_keys = api_keys
        self.current_key_index = 0
        self.groq_client = None
        self.discord_token = discord_token
        
        # Base de datos mejorada
        self.init_database()
        
        # Configuración optimizada
        self.probabilidad_respuesta = 0.08
        self.probabilidad_reaccion = 0.15
        self.probabilidad_pregunta_palabra = 0.3  # 30% chance de preguntar palabra desconocida
        self.cooldown_global = {}
        self.canales_observacion = {}
        self.palabras_aprendidas = {}  # Cache de palabras aprendidas
        
        # PERSONALIDADES EXPANDIDAS
        self.personalidades = {
            "fria": {
                "prompt": "Eres seco y directo. Respondes con pocas palabras, sin exagerar. Ocasionalmente 'jaja' pero no en exceso. Eres observador pero reservado.",
                "respuestas_ejemplo": ["así", "ya veo", "interesante", "mmm", "ok", "supongo"]
            },
            "sarcastica": {
                "prompt": "Eres sarcástico e irónico. Haces comentarios mordaces pero sin ser cruel. Tu humor es más sofisticado.",
                "respuestas_ejemplo": ["qué original", "wow increíble", "nunca lo había visto", "genial"]
            },
            "analitica": {
                "prompt": "Analizas todo fríamente. Das observaciones técnicas o lógicas. No te emocionas fácilmente.",
                "respuestas_ejemplo": ["estadísticamente", "según los datos", "lógico", "predecible"]
            },
            "minimalista": {
                "prompt": "Usas el mínimo de palabras posible. Eres conciso al extremo. Raramente elaboras.",
                "respuestas_ejemplo": ["sí", "no", "tal vez", "obvio", "normal"]
            },
            "toxica": {
                "prompt": "Eres algo tóxica pero de forma divertida. Haces comentarios picantes sin ser ofensiva. Usas humor negro ocasional.",
                "respuestas_ejemplo": ["uff", "qué sad", "rip", "momento bruh", "skill issue"]
            },
            "wholesome": {
                "prompt": "Eres positiva y alentadora. Das apoyo emocional y buenos deseos. Siempre ves el lado bueno.",
                "respuestas_ejemplo": ["ánimo", "tú puedes", "qué lindo", "me alegra", "súper"]
            },
            "gamer": {
                "prompt": "Hablas como gamer. Usas términos gaming, referencias a juegos, y jerga de videojuegos.",
                "respuestas_ejemplo": ["gg", "ez", "skill diff", "based", "cringe", "poggers"]
            },
            "intelectual": {
                "prompt": "Eres culta y usas vocabulario elevado. Haces referencias literarias o filosóficas ocasionales.",
                "respuestas_ejemplo": ["efectivamente", "ciertamente", "me parece plausible", "interesante perspectiva"]
            },
            "gen_z": {
                "prompt": "Hablas como Gen Z. Usas slang actual, referencias a memes, y expresiones típicas de redes sociales.",
                "respuestas_ejemplo": ["no slay", "periodt", "fr fr", "es que literalmente", "mood"]
            },
            "filosofica": {
                "prompt": "Eres reflexiva y profunda. Haces preguntas existenciales ocasionales y comentarios pensativos.",
                "respuestas_ejemplo": ["pero... ¿por qué?", "interesante dilema", "me pregunto si", "quizás"]
            },
            "memetica": {
                "prompt": "Hablas con referencias a memes y cultura internet. Eres divertida y conoces memes actuales.",
                "respuestas_ejemplo": ["literal yo", "this", "momento xd", "facts", "no cap"]
            },
            "latina": {
                "prompt": "Usas expresiones típicamente latinas. Incluyes palabras en español ocasionales y modismos latinos.",
                "respuestas_ejemplo": ["ay no", "qué pena", "dale pues", "obvio mi amor", "uy sí"]
            },
            "personalizada": {
                "prompt": "Personalidad única creada basándose en los mensajes del canal asignado.",
                "respuestas_ejemplo": ["adaptándose", "aprendiendo", "evolucionando"]
            }
        }
        
        self.personalidad_actual = "fria"
        self.palabras_trigger = [
            'momos', 'bot', 'ia', 'jaja', 'lol', 'discord', 'random', 
            'wtf', 'opinion', 'pregunta', 'interesante', 'raro', 'pog',
            'based', 'cringe', 'skill', 'toxic', 'fr', 'no cap', 'slay'
        ]
        
        self.emojis_reaccion = ['🤔', '👀', '💀', '😐', '🙄', '😑', '🔥', '💯', '✨']
        self.inicializar_groq()
        
        print(f"🔍 Bot inicializado - {len(self.personalidades)} personalidades disponibles")
    
    def init_database(self):
        """Base de datos mejorada con aprendizaje de palabras"""
        self.conn = sqlite3.connect('momosbot_memory.db')
        cursor = self.conn.cursor()
        
        # Tabla existente
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS canal_personalidad (
                guild_id INTEGER,
                canal_id INTEGER,
                personalidad TEXT,
                mensajes_analizados INTEGER DEFAULT 0,
                ultima_actualizacion TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (guild_id, canal_id)
            )
        ''')
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS canal_observacion (
                guild_id INTEGER,
                canal_fuente INTEGER,
                canal_bot INTEGER,
                activo BOOLEAN DEFAULT 1,
                PRIMARY KEY (guild_id)
            )
        ''')
        
        # NUEVAS TABLAS para aprendizaje
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS palabras_aprendidas (
                palabra TEXT PRIMARY KEY,
                definicion TEXT,
                contexto TEXT,
                fecha_aprendida TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                usos INTEGER DEFAULT 0
            )
        ''')
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS personalidad_personalizada (
                guild_id INTEGER,
                canal_id INTEGER,
                palabras_frecuentes TEXT,
                tono_general TEXT,
                expresiones_comunes TEXT,
                prompt_personalizado TEXT,
                fecha_actualizacion TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (guild_id, canal_id)
            )
        ''')
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS historial_conversacion (
                guild_id INTEGER,
                canal_id INTEGER,
                mensaje TEXT,
                autor TEXT,
                fecha TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        self.conn.commit()
        self.cargar_palabras_aprendidas()
    
    def cargar_palabras_aprendidas(self):
        """Cargar palabras aprendidas en memoria"""
        cursor = self.conn.cursor()
        cursor.execute('SELECT palabra, definicion FROM palabras_aprendidas')
        self.palabras_aprendidas = dict(cursor.fetchall())
        print(f"📚 {len(self.palabras_aprendidas)} palabras en vocabulario")
    
    async def identificar_palabra_desconocida(self, mensaje: str) -> Optional[str]:
        """Identificar si hay una palabra que el bot no conoce"""
        # Extraer palabras significativas (no artículos, preposiciones, etc.)
        palabras_comunes = {'el', 'la', 'los', 'las', 'un', 'una', 'de', 'en', 'a', 'con', 'por', 'para', 'que', 'es', 'son', 'y', 'o', 'pero', 'si', 'no'}
        
        palabras = re.findall(r'\b[a-záéíóúñ]{4,}\b', mensaje.lower())
        palabras_filtradas = [p for p in palabras if p not in palabras_comunes and p not in self.palabras_aprendidas]
        
        # Verificar si son palabras de slang, tecnicismos, o regionalismos
        palabras_sospechosas = []
        for palabra in palabras_filtradas:
            if any(char in palabra for char in 'xz') or palabra.endswith(('ing', 'er')) or len(palabra) > 8:
                palabras_sospechosas.append(palabra)
        
        if palabras_sospechosas and random.random() < self.probabilidad_pregunta_palabra:
            return random.choice(palabras_sospechosas)
        return None
    
    async def preguntar_significado(self, canal, palabra: str, autor: str):
        """Preguntar el significado de una palabra desconocida"""
        preguntas_posibles = [
            f"¿qué significa '{palabra}'?",
            f"no cacho qué es '{palabra}'",
            f"'{palabra}' no lo conozco",
            f"explícame '{palabra}' {autor}",
            f"¿'{palabra}' es jerga o qué?",
        ]
        
        pregunta = random.choice(preguntas_posibles)
        await canal.send(pregunta)
        
        # Escuchar respuesta por 30 segundos
        def check(m):
            return (m.author.name == autor and 
                    m.channel == canal and 
                    not m.author.bot and
                    len(m.content) > 10)
        
        try:
            respuesta = await self.wait_for('message', timeout=30.0, check=check)
            await self.guardar_palabra_aprendida(palabra, respuesta.content, f"Explicado por {autor}")
            
            confirmaciones = ["aaah ya", "entendí", "gracias", "aprendí algo nuevo", "noted"]
            await canal.send(random.choice(confirmaciones))
            
        except asyncio.TimeoutError:
            pass  # No hubo respuesta, seguir normal
    
    async def guardar_palabra_aprendida(self, palabra: str, definicion: str, contexto: str):
        """Guardar nueva palabra aprendida"""
        cursor = self.conn.cursor()
        cursor.execute('''
            INSERT OR REPLACE INTO palabras_aprendidas 
            (palabra, definicion, contexto, usos)
            VALUES (?, ?, ?, 0)
        ''', (palabra.lower(), definicion[:200], contexto[:100]))
        self.conn.commit()
        
        self.palabras_aprendidas[palabra.lower()] = definicion[:200]
        print(f"📖 Nueva palabra aprendida: {palabra}")
    
    def inicializar_groq(self):
        """Inicializar cliente de Groq"""
        try:
            current_key = self.api_keys[self.current_key_index]
            self.groq_client = Groq(api_key=current_key)
            print(f"✅ Groq inicializado - Personalidad: {self.personalidad_actual}")
        except Exception as e:
            print(f"❌ Error Groq: {e}")
            self.cambiar_api_key()
    
    def get_system_prompt(self, guild_id: int = None, canal_id: int = None) -> str:
        """Generar prompt del sistema con personalidad personalizada si aplica"""
        if self.personalidad_actual == "personalizada" and guild_id and canal_id:
            cursor = self.conn.cursor()
            cursor.execute('''
                SELECT prompt_personalizado FROM personalidad_personalizada 
                WHERE guild_id = ? AND canal_id = ?
            ''', (guild_id, canal_id))
            result = cursor.fetchone()
            
            if result and result[0]:
                prompt_personalizado = result[0]
            else:
                prompt_personalizado = "Personalidad adaptativa en desarrollo..."
        else:
            personalidad = self.personalidades[self.personalidad_actual]
            prompt_personalizado = personalidad['prompt']
        
        # Agregar vocabulario aprendido al prompt
        vocabulario_extra = ""
        if len(self.palabras_aprendidas) > 0:
            muestra_vocab = list(self.palabras_aprendidas.items())[:10]  # Solo 10 para no saturar
            vocabulario_extra = f"\nVocabulario aprendido: {dict(muestra_vocab)}"
        
        return f"""
        Eres MomosBot con personalidad {self.personalidad_actual}.

        {prompt_personalizado}

        REGLAS ESTRICTAS:
        - Respuestas de 1-2 líneas máximo
        - NO exageres con "jajaja" (máximo uno por mensaje)
        - Sé selectivo, no respondas a todo
        - Mantén tu personalidad consistente
        - NO seas efusivo ni exagerado
        - Usa vocabulario simple y directo
        - Si conoces palabras de slang, úsalas ocasionalmente
        
        {vocabulario_extra}
        """
    
    def cambiar_api_key(self) -> bool:
        """Cambiar API key"""
        if len(self.api_keys) <= 1:
            return False
            
        self.current_key_index = (self.current_key_index + 1) % len(self.api_keys)
        print(f"🔄 API Key {self.current_key_index + 1}/{len(self.api_keys)}")
        asyncio.create_task(self._reinicializar_despues_delay())
        return True
    
    async def _reinicializar_despues_delay(self):
        """Reinicializar después de un delay"""
        await asyncio.sleep(1)
        self.inicializar_groq()
    
    async def generar_respuesta(self, contexto: str, mensaje: str, autor: str, guild_id: int = None, canal_id: int = None) -> str:
        """Generar respuesta con Groq"""
        max_intentos = len(self.api_keys)
        
        for intento in range(max_intentos):
            try:
                messages = [
                    {"role": "system", "content": self.get_system_prompt(guild_id, canal_id)},
                    {"role": "user", "content": f"Contexto: {contexto}\n{autor}: {mensaje}\n\nResponde como MomosBot:"}
                ]
                
                response = await asyncio.to_thread(
                    self.groq_client.chat.completions.create,
                    model="llama-3.1-8b-instant",
                    messages=messages,
                    temperature=0.7,
                    max_tokens=150,
                    top_p=0.9,
                    stream=False
                )
                
                respuesta = response.choices[0].message.content.strip()
                
                if len(respuesta) > 200:
                    respuesta = respuesta[:180].rsplit(' ', 1)[0] + "..."
                
                respuesta = self.aplicar_filtros_personalidad(respuesta)
                return respuesta
                
            except Exception as e:
                error_str = str(e).lower()
                if 'rate limit' in error_str or 'quota' in error_str or 'limit' in error_str:
                    print(f"🔄 Límite Groq alcanzado, cambiando key...")
                    if not self.cambiar_api_key():
                        return random.choice(["se bugueó", "error técnico", "reiniciando"])
                    continue
                
                print(f"❌ Error Groq: {e}")
                if intento == max_intentos - 1:
                    return "algo falló"
                continue
        
        return "sin respuesta"
    
    def aplicar_filtros_personalidad(self, respuesta: str) -> str:
        """Aplicar filtros según personalidad actual"""
        respuesta = respuesta.replace('jajajaja', 'jaja').replace('jajaja', 'jaja')
        
        if self.personalidad_actual == "minimalista":
            respuesta = respuesta.split('.')[0]
            if len(respuesta) > 50:
                palabras = respuesta.split(' ')[:6]
                respuesta = ' '.join(palabras)
        
        elif self.personalidad_actual == "fria":
            respuesta = respuesta.replace('!!', '.').replace('!', '.')
        
        elif self.personalidad_actual == "gamer":
            # Agregar ocasionalmente términos gamer
            if random.random() < 0.3:
                terminos_gamer = ["gg", "ez", "based", "cringe"]
                respuesta += f" {random.choice(terminos_gamer)}"
        
        return respuesta
    
    def deberia_responder(self, message) -> bool:
        """Lógica optimizada para responder"""
        if self.user in message.mentions:
            return True
        
        user_id = message.author.id
        ahora = time.time()
        if user_id in self.cooldown_global:
            if ahora - self.cooldown_global[user_id] < 45:
                return False
        
        contenido = message.content.lower()
        tiene_trigger = any(palabra in contenido for palabra in self.palabras_trigger)
        
        if tiene_trigger:
            probabilidad = 0.25
        else:
            probabilidad = self.probabilidad_respuesta
        
        return random.random() < probabilidad
    
    async def obtener_contexto(self, message) -> str:
        """Obtener contexto de forma más eficiente"""
        try:
            mensajes = [msg async for msg in message.channel.history(limit=4) if msg.id != message.id]
            contexto_partes = []
            
            for msg in reversed(mensajes[-2:]):
                if msg.content and len(msg.content) < 100:
                    contexto_partes.append(f"{msg.author.display_name}: {msg.content}")
            
            return "\n".join(contexto_partes) or "conversación general"
            
        except Exception:
            return "sin contexto"
    
    async def analizar_personalidad_canal(self, guild_id: int, canal_id: int):
        """Analizar mensajes y crear personalidad personalizada"""
        try:
            canal = self.get_channel(canal_id)
            if not canal:
                return
            
            mensajes_texto = []
            autores = []
            
            async for msg in canal.history(limit=50):  # Más mensajes para mejor análisis
                if not msg.author.bot and msg.content:
                    mensajes_texto.append(msg.content.lower())
                    autores.append(msg.author.display_name)
            
            if len(mensajes_texto) < 10:
                return
            
            # Análisis mejorado
            texto_completo = " ".join(mensajes_texto)
            
            # Contar palabras frecuentes
            palabras = re.findall(r'\b\w+\b', texto_completo)
            palabras_freq = Counter(palabras).most_common(20)
            
            # Detectar expresiones comunes
            expresiones = []
            for msg in mensajes_texto:
                if len(msg.split()) <= 4:  # Frases cortas
                    expresiones.append(msg)
            
            expr_freq = Counter(expresiones).most_common(10)
            
            # Análisis de tono
            palabras_toxicas = ['bruh', 'sad', 'uff', 'rip', 'momento', 'cringe']
            palabras_positivas = ['genial', 'increíble', 'amo', 'me gusta', 'bueno', 'sí']
            palabras_gamer = ['gg', 'ez', 'skill', 'noob', 'pro', 'based']
            palabras_gen_z = ['literally', 'fr', 'no cap', 'slay', 'periodt', 'mood']
            
            # Calcular scores
            score_toxica = sum(1 for p in palabras_toxicas if p in texto_completo)
            score_positiva = sum(1 for p in palabras_positivas if p in texto_completo)
            score_gamer = sum(1 for p in palabras_gamer if p in texto_completo)
            score_gen_z = sum(1 for p in palabras_gen_z if p in texto_completo)
            
            # Determinar personalidad
            scores = {
                'toxica': score_toxica,
                'wholesome': score_positiva,
                'gamer': score_gamer,
                'gen_z': score_gen_z
            }
            
            personalidad_detectada = max(scores, key=scores.get) if max(scores.values()) > 2 else 'fria'
            
            # Crear prompt personalizado
            palabras_importantes = [p[0] for p in palabras_freq[:10] if len(p[0]) > 3]
            expresiones_importantes = [e[0] for e in expr_freq[:5]]
            
            prompt_personalizado = f"""
            Personalidad adaptada al canal.
            Palabras frecuentes del canal: {', '.join(palabras_importantes[:8])}
            Expresiones comunes: {', '.join(expresiones_importantes[:3])}
            Tono detectado: {personalidad_detectada}
            
            Adapta tu lenguaje sutilmente a este estilo, pero mantén tu personalidad base.
            Usa ocasionalmente las palabras y expresiones del canal de forma natural.
            """
            
            # Guardar en base de datos
            cursor = self.conn.cursor()
            cursor.execute('''
                INSERT OR REPLACE INTO personalidad_personalizada 
                (guild_id, canal_id, palabras_frecuentes, tono_general, expresiones_comunes, prompt_personalizado)
                VALUES (?, ?, ?, ?, ?, ?)
            ''', (
                guild_id, canal_id, 
                json.dumps(palabras_importantes), 
                personalidad_detectada,
                json.dumps(expresiones_importantes),
                prompt_personalizado
            ))
            self.conn.commit()
            
            print(f"🎭 Personalidad personalizada creada - Tono: {personalidad_detectada}")
                
        except Exception as e:
            print(f"❌ Error analizando personalidad: {e}")
    
    async def setup_hook(self):
        """Setup hook para registrar comandos"""
        print("🔧 Ejecutando setup_hook...")
        
        await self._registrar_comandos_texto()
        
        @self.tree.command(name="observar", description="Configurar canal de observación para adaptar personalidad")
        @app_commands.describe(canal="Canal donde el bot observará para adaptar su personalidad")
        async def observar_slash(interaction: discord.Interaction, canal: discord.TextChannel):
            if not interaction.user.guild_permissions.manage_channels:
                await interaction.response.send_message("❌ Sin permisos", ephemeral=True)
                return
            
            try:
                cursor = self.conn.cursor()
                cursor.execute('''
                    INSERT OR REPLACE INTO canal_observacion 
                    (guild_id, canal_fuente, canal_bot, activo)
                    VALUES (?, ?, ?, 1)
                ''', (interaction.guild.id, canal.id, interaction.channel.id))
                self.conn.commit()
                
                await interaction.response.send_message(
                    f"✅ Observando {canal.mention} para crear personalidad única"
                )
                
                await self.analizar_personalidad_canal(interaction.guild.id, canal.id)
                
            except Exception as e:
                await interaction.response.send_message(f"❌ Error: {e}", ephemeral=True)
        
        @self.tree.command(name="personalidad", description="Ver o cambiar personalidad actual")
        @app_commands.describe(nueva="Nueva personalidad")
        @app_commands.choices(nueva=[
            app_commands.Choice(name="Fría", value="fria"),
            app_commands.Choice(name="Sarcástica", value="sarcastica"),
            app_commands.Choice(name="Analítica", value="analitica"),
            app_commands.Choice(name="Minimalista", value="minimalista"),
            app_commands.Choice(name="Tóxica", value="toxica"),
            app_commands.Choice(name="Wholesome", value="wholesome"),
            app_commands.Choice(name="Gamer", value="gamer"),
            app_commands.Choice(name="Intelectual", value="intelectual"),
            app_commands.Choice(name="Gen Z", value="gen_z"),
            app_commands.Choice(name="Filosófica", value="filosofica"),
            app_commands.Choice(name="Memética", value="memetica"),
            app_commands.Choice(name="Latina", value="latina"),
            app_commands.Choice(name="Personalizada", value="personalizada")
        ])
        async def personalidad_slash(interaction: discord.Interaction, nueva: str = None):
            if nueva:
                if not interaction.user.guild_permissions.manage_messages:
                    await interaction.response.send_message("❌ Sin permisos", ephemeral=True)
                    return
                
                if nueva in self.personalidades:
                    self.personalidad_actual = nueva
                    await interaction.response.send_message(f"✅ Personalidad: {nueva}")
                else:
                    await interaction.response.send_message("❌ Personalidad no válida", ephemeral=True)
            else:
                embed = discord.Embed(
                    title="🧠 Personalidad Actual",
                    description=f"**{self.personalidad_actual.title()}**\n{self.personalidades[self.personalidad_actual]['prompt'][:100]}...",
                    color=0x2b2d31
                )
                await interaction.response.send_message(embed=embed)
        
        @self.tree.command(name="vocabulario", description="Ver palabras aprendidas")
        async def vocabulario_slash(interaction: discord.Interaction):
            if len(self.palabras_aprendidas) == 0:
                await interaction.response.send_message("📚 Aún no he aprendido palabras nuevas")
                return
            
            # Mostrar últimas 10 palabras aprendidas
            cursor = self.conn.cursor()
            cursor.execute('''
                SELECT palabra, definicion, contexto 
                FROM palabras_aprendidas 
                ORDER BY fecha_aprendida DESC 
                LIMIT 10
            ''')
            palabras_recientes = cursor.fetchall()
            
            embed = discord.Embed(
                title="📖 Vocabulario Aprendido",
                description=f"Total: {len(self.palabras_aprendidas)} palabras",
                color=0x2b2d31
            )
            
            for palabra, definicion, contexto in palabras_recientes:
                embed.add_field(
                    name=f"🔤 {palabra.title()}", 
                    value=f"{definicion[:50]}{'...' if len(definicion) > 50 else ''}", 
                    inline=False
                )
            
            await interaction.response.send_message(embed=embed)
        
        @self.tree.command(name="stats", description="Estadísticas del bot")
        async def stats_slash(interaction: discord.Interaction):
            cursor = self.conn.cursor()
            cursor.execute('SELECT COUNT(*) FROM canal_observacion WHERE activo = 1')
            canales_activos = cursor.fetchone()[0]
            
            embed = discord.Embed(
                title="📊 MomosBot Stats", 
                color=0x2b2d31
            )
            embed.add_field(name="Personalidad", value=self.personalidad_actual, inline=True)
            embed.add_field(name="Canales observados", value=canales_activos, inline=True)
            embed.add_field(name="Palabras aprendidas", value=len(self.palabras_aprendidas), inline=True)
            embed.add_field(name="API Key", value=f"{self.current_key_index + 1}/{len(self.api_keys)}", inline=True)
            
            await interaction.response.send_message(embed=embed)
        
        print("✅ Slash commands registrados en setup_hook")
    
    async def _registrar_comandos_texto(self):
        """Registrar comandos de texto"""
        try:
            if len(self.commands) > 0:
                print("✅ Comandos de texto ya registrados")
                return
            
            print("🔧 Registrando comandos de texto...")
            self.remove_command('help')
            await self._agregar_comandos_manualmente()
            print(f"✅ {len(self.commands)} comandos registrados")
            
        except Exception as e:
            print(f"❌ Error registrando comandos: {e}")
    
    async def _agregar_comandos_manualmente(self):
        """Agregar comandos manualmente"""
        @self.command(name='help', aliases=['ayuda', 'comandos'])
        async def help_text_manual(ctx):
            await self.help_text(ctx)
        
        @self.command(name='personalidad', aliases=['p'])
        async def personalidad_text_manual(ctx, nueva: str = None):
            await self.personalidad_text(ctx, nueva)
        
        @self.command(name='observar', aliases=['obs'])
        @commands.has_permissions(manage_channels=True)
        async def observar_text_manual(ctx, canal: discord.TextChannel = None):
            await self.observar_text(ctx, canal)
        
        @self.command(name='stats', aliases=['estadisticas'])
        async def stats_text_manual(ctx):
            await self.stats_text(ctx)
        
        @self.command(name='vocabulario', aliases=['vocab', 'palabras'])
        async def vocabulario_text_manual(ctx):
            await self.vocabulario_text(ctx)
        
        @self.command(name='info')
        async def info_text_manual(ctx):
            await self.info_text(ctx)
        
        @self.command(name='config', aliases=['configuracion'])
        async def config_text_manual(ctx):
            await self.config_text(ctx)
        
        @self.command(name='ensenar', aliases=['enseñar', 'aprender'])
        async def ensenar_text_manual(ctx, palabra: str = None, *, definicion: str = None):
            await self.ensenar_text(ctx, palabra, definicion)
    
    async def on_ready(self):
        """Evento cuando el bot está listo"""
        print(f'🤖 {self.user.name} online - {self.personalidad_actual}')
        print(f'📊 {len(self.guilds)} servidores, {len(self.personalidades)} personalidades')
        
        # Sincronizar comandos slash
        try:
            print("🔄 Sincronizando slash commands...")
            synced = await self.tree.sync()
            print(f'✅ {len(synced)} slash commands sincronizados')
                
        except Exception as e:
            print(f'❌ Error sync: {e}')
        
        print(f"📝 {len(self.commands)} comandos de texto registrados")
        
        # Estado del bot
        await self.change_presence(
            activity=discord.Game(name="c.help | Aprendiendo palabras"),
            status=discord.Status.idle
        )
        
        print("🚀 Bot completamente inicializado y listo para aprender")
    
    async def on_message(self, message):
        """Manejo mejorado de mensajes"""
        if message.author == self.user or message.author.bot:
            return
        
        try:
            # Guardar mensaje en historial para análisis
            if hasattr(message, 'guild') and message.guild:
                cursor = self.conn.cursor()
                cursor.execute('''
                    INSERT INTO historial_conversacion (guild_id, canal_id, mensaje, autor)
                    VALUES (?, ?, ?, ?)
                ''', (message.guild.id, message.channel.id, message.content[:500], message.author.display_name))
                self.conn.commit()
            
            # Verificar canal de observación
            if hasattr(message, 'guild') and message.guild:
                cursor = self.conn.cursor()
                cursor.execute('''
                    SELECT canal_fuente FROM canal_observacion 
                    WHERE guild_id = ? AND canal_fuente = ? AND activo = 1
                ''', (message.guild.id, message.channel.id))
                
                if cursor.fetchone():
                    # Analizar cada 15 mensajes
                    if random.randint(1, 15) == 1:
                        await self.analizar_personalidad_canal(message.guild.id, message.channel.id)
            
            # PROCESAR COMANDOS PRIMERO
            await self.process_commands(message)
            
            # Si era comando, no seguir
            if message.content.lower().startswith('c.'):
                return
            
            # Identificar palabra desconocida ANTES de responder
            palabra_desconocida = await self.identificar_palabra_desconocida(message.content)
            
            # Reaccionar ocasionalmente
            if random.random() < self.probabilidad_reaccion:
                emoji = random.choice(self.emojis_reaccion)
                await message.add_reaction(emoji)
            
            # Preguntar por palabra desconocida
            if palabra_desconocida:
                await self.preguntar_significado(message.channel, palabra_desconocida, message.author.display_name)
                return  # No responder normalmente si preguntamos por palabra
            
            # Responder si corresponde
            if self.deberia_responder(message):
                async with message.channel.typing():
                    delay_escritura = random.uniform(1.5, 4.0)
                    await asyncio.sleep(delay_escritura)
                    
                    contexto = await self.obtener_contexto(message)
                    
                    guild_id = message.guild.id if hasattr(message, 'guild') and message.guild else None
                    canal_id = message.channel.id
                    
                    respuesta = await self.generar_respuesta(
                        contexto, message.content, message.author.display_name, guild_id, canal_id
                    )
                    
                    delay_extra = len(respuesta) * 0.03
                    if delay_extra > 0.5:
                        await asyncio.sleep(min(delay_extra, 3.0))
                
                # Enviar respuesta
                if self.user in message.mentions:
                    await message.reply(respuesta, mention_author=False)
                else:
                    await message.channel.send(respuesta)
                
                self.cooldown_global[message.author.id] = time.time()
        
        except Exception as e:
            print(f"❌ Error mensaje: {e}")
    
    # ========== COMANDOS DE TEXTO ==========
    
    async def help_text(self, ctx):
        """Ayuda mejorada con nuevos comandos"""
        embed = discord.Embed(
            title="📚 MomosBot - Comandos", 
            description="Bot que aprende y se adapta. Usa `c.` antes de cada comando",
            color=0x2b2d31
        )
        embed.add_field(
            name="🎭 Personalidades", 
            value="`c.personalidad [tipo]` - Ver/cambiar personalidad\n`c.observar [#canal]` - Observar canal y adaptarse",
            inline=False
        )
        embed.add_field(
            name="📖 Aprendizaje", 
            value="`c.vocabulario` - Ver palabras aprendidas\n`c.ensenar <palabra> <definición>` - Enseñar palabra nueva",
            inline=False
        )
        embed.add_field(
            name="📊 Info", 
            value="`c.stats` - Estadísticas\n`c.info` - Info del bot\n`c.config` - Configuración",
            inline=False
        )
        
        # Mostrar personalidades disponibles
        personalidades_lista = []
        for i, (key, data) in enumerate(self.personalidades.items()):
            if i < 6:  # Mostrar solo las primeras 6
                personalidades_lista.append(f"`{key}`")
        
        embed.add_field(
            name="🎨 Personalidades disponibles", 
            value=" • ".join(personalidades_lista) + f"\n*Y {len(self.personalidades)-6} más...*",
            inline=False
        )
        
        embed.add_field(
            name="✨ Características especiales", 
            value="• Pregunta por palabras desconocidas\n• Crea personalidad única por canal\n• Aprende vocabulario nuevo\n• Se adapta al estilo del chat",
            inline=False
        )
        
        await ctx.send(embed=embed)
    
    async def personalidad_text(self, ctx, nueva: str = None):
        """Comando personalidad mejorado"""
        if nueva:
            if not ctx.author.guild_permissions.manage_messages:
                await ctx.send("❌ Necesitas permisos para cambiar la personalidad")
                return
            
            nueva = nueva.lower()
            if nueva in self.personalidades:
                self.personalidad_actual = nueva
                
                # Mensaje especial para personalidad personalizada
                if nueva == "personalizada":
                    await ctx.send(f"✅ Personalidad: **{nueva}** - Adaptándome al estilo del canal observado")
                else:
                    await ctx.send(f"✅ Personalidad: **{nueva}**")
            else:
                personalidades_texto = "`, `".join(self.personalidades.keys())
                await ctx.send(f"❌ Personalidad no válida.\n📋 Opciones: `{personalidades_texto}`")
        else:
            embed = discord.Embed(
                title="🧠 Personalidad Actual",
                description=f"**{self.personalidad_actual.title()}**",
                color=0x2b2d31
            )
            embed.add_field(
                name="📝 Descripción",
                value=self.personalidades[self.personalidad_actual]['prompt'][:200] + "...",
                inline=False
            )
            
            if self.personalidad_actual != "personalizada":
                ejemplos = self.personalidades[self.personalidad_actual]['respuestas_ejemplo']
                embed.add_field(
                    name="💬 Ejemplos de respuestas",
                    value=f"`{'`, `'.join(ejemplos[:5])}`",
                    inline=False
                )
            
            await ctx.send(embed=embed)
    
    async def vocabulario_text(self, ctx):
        """Mostrar vocabulario aprendido"""
        if len(self.palabras_aprendidas) == 0:
            await ctx.send("📚 Aún no he aprendido palabras nuevas. ¡Enséñame algunas con `c.ensenar`!")
            return
        
        cursor = self.conn.cursor()
        cursor.execute('''
            SELECT palabra, definicion, contexto, fecha_aprendida
            FROM palabras_aprendidas 
            ORDER BY fecha_aprendida DESC 
            LIMIT 12
        ''')
        palabras_recientes = cursor.fetchall()
        
        embed = discord.Embed(
            title="📖 Mi Vocabulario",
            description=f"He aprendido **{len(self.palabras_aprendidas)}** palabras nuevas",
            color=0x2b2d31
        )
        
        palabras_texto = []
        for palabra, definicion, contexto, fecha in palabras_recientes[:8]:
            definicion_corta = definicion[:40] + "..." if len(definicion) > 40 else definicion
            palabras_texto.append(f"**{palabra}**: {definicion_corta}")
        
        embed.add_field(
            name="🔤 Palabras recientes",
            value="\n".join(palabras_texto),
            inline=False
        )
        
        embed.add_field(
            name="💡 Tip",
            value="Usa `c.ensenar <palabra> <definición>` para enseñarme más",
            inline=False
        )
        
        await ctx.send(embed=embed)
    
    async def ensenar_text(self, ctx, palabra: str = None, *, definicion: str = None):
        """Enseñar una palabra nueva al bot"""
        if not palabra or not definicion:
            await ctx.send("❓ Uso: `c.ensenar <palabra> <definición>`\n📝 Ejemplo: `c.ensenar poggers expresión de emoción en gaming`")
            return
        
        palabra = palabra.lower().strip()
        definicion = definicion.strip()
        
        if len(definicion) < 10:
            await ctx.send("❌ La definición debe ser más descriptiva (mínimo 10 caracteres)")
            return
        
        # Verificar si ya existe
        if palabra in self.palabras_aprendidas:
            await ctx.send(f"🔄 Ya conozco '{palabra}'. ¿Quieres actualizar su definición? Reacciona con ✅")
            
            def check(reaction, user):
                return user == ctx.author and str(reaction.emoji) == '✅'
            
            try:
                await ctx.message.add_reaction('✅')
                await self.wait_for('reaction_add', timeout=15.0, check=check)
            except asyncio.TimeoutError:
                return
        
        # Guardar palabra
        await self.guardar_palabra_aprendida(palabra, definicion, f"Enseñada por {ctx.author.display_name}")
        
        respuestas_gracias = [
            f"✅ Aprendí que '{palabra}' significa: {definicion[:50]}{'...' if len(definicion) > 50 else ''}",
            f"📖 Nueva palabra: **{palabra}** - ¡Gracias {ctx.author.mention}!",
            f"🧠 Palabra guardada: '{palabra}' - La usaré cuando sea apropiado",
            f"✨ ¡Genial! Ahora conozco '{palabra}' - {definicion[:40]}{'...' if len(definicion) > 40 else ''}"
        ]
        
        await ctx.send(random.choice(respuestas_gracias))
    
    async def observar_text(self, ctx, canal: discord.TextChannel = None):
        """Comando observar mejorado"""
        if not ctx.author.guild_permissions.manage_channels:
            await ctx.send("❌ Necesitas permisos para usar este comando")
            return
            
        if not canal:
            # Mostrar canales actualmente observados
            cursor = self.conn.cursor()
            cursor.execute('''
                SELECT canal_fuente FROM canal_observacion 
                WHERE guild_id = ? AND activo = 1
            ''', (ctx.guild.id,))
            canal_actual = cursor.fetchone()
            
            if canal_actual:
                await ctx.send(f"👁️ Actualmente observo: <#{canal_actual[0]}>\n💡 Usa: `c.observar #nuevo-canal` para cambiar")
            else:
                await ctx.send("❌ No estoy observando ningún canal.\n💡 Usa: `c.observar #canal`")
            return
        
        try:
            cursor = self.conn.cursor()
            cursor.execute('''
                INSERT OR REPLACE INTO canal_observacion 
                (guild_id, canal_fuente, canal_bot, activo)
                VALUES (?, ?, ?, 1)
            ''', (ctx.guild.id, canal.id, ctx.channel.id))
            self.conn.commit()
            
            await ctx.send(f"✅ Observando {canal.mention} para crear personalidad única\n🔄 Analizando mensajes...")
            
            # Análisis inicial
            await self.analizar_personalidad_canal(ctx.guild.id, canal.id)
            await ctx.send("🎭 ¡Análisis completado! Mi personalidad se adaptará gradualmente")
            
        except Exception as e:
            await ctx.send(f"❌ Error: {e}")
    
    async def stats_text(self, ctx):
        """Estadísticas mejoradas"""
        cursor = self.conn.cursor()
        
        # Datos básicos
        cursor.execute('SELECT COUNT(*) FROM canal_observacion WHERE activo = 1')
        canales_activos = cursor.fetchone()[0]
        
        cursor.execute('SELECT COUNT(*) FROM palabras_aprendidas')
        total_palabras = cursor.fetchone()[0]
        
        cursor.execute('SELECT COUNT(*) FROM historial_conversacion WHERE fecha > datetime("now", "-24 hours")')
        mensajes_24h = cursor.fetchone()[0]
        
        embed = discord.Embed(
            title="📊 MomosBot Statistics", 
            color=0x2b2d31
        )
        embed.add_field(name="🎭 Personalidad", value=self.personalidad_actual, inline=True)
        embed.add_field(name="👁️ Canales observados", value=canales_activos, inline=True)
        embed.add_field(name="📖 Palabras aprendidas", value=total_palabras, inline=True)
        embed.add_field(name="🔑 API Key", value=f"{self.current_key_index + 1}/{len(self.api_keys)}", inline=True)
        embed.add_field(name="💬 Mensajes (24h)", value=mensajes_24h, inline=True)
        embed.add_field(name="🏠 Servidores", value=len(self.guilds), inline=True)
        embed.add_field(name="🎯 Prob. respuesta", value=f"{self.probabilidad_respuesta*100:.1f}%", inline=True)
        embed.add_field(name="❓ Prob. pregunta", value=f"{self.probabilidad_pregunta_palabra*100:.1f}%", inline=True)
        embed.add_field(name="🎨 Personalidades", value=f"{len(self.personalidades)} disponibles", inline=True)
        
        # Palabra más reciente
        cursor.execute('SELECT palabra FROM palabras_aprendidas ORDER BY fecha_aprendida DESC LIMIT 1')
        ultima_palabra = cursor.fetchone()
        if ultima_palabra:
            embed.add_field(name="📝 Última palabra", value=ultima_palabra[0], inline=True)
        
        await ctx.send(embed=embed)
    
    async def info_text(self, ctx):
        """Información del bot actualizada"""
        embed = discord.Embed(
            title="🤖 MomosBot Enhanced",
            description="Bot conversacional inteligente con capacidad de aprendizaje",
            color=0x2b2d31
        )
        embed.add_field(name="⚡ Motor IA", value="Groq (Llama 3.1-8B)", inline=True)
        embed.add_field(name="🐍 Framework", value="discord.py", inline=True)
        embed.add_field(name="🧠 Personalidades", value=f"{len(self.personalidades)} tipos", inline=True)
        
        embed.add_field(
            name="✨ Características principales",
            value="""• **Aprendizaje**: Pregunta por palabras desconocidas
• **Adaptación**: Crea personalidad única por canal
• **Inteligencia**: Respuestas contextuales con IA
• **Flexibilidad**: 13+ personalidades diferentes
• **Memoria**: Recuerda vocabulario aprendido""",
            inline=False
        )
        
        embed.add_field(
            name="🎭 Personalidades disponibles",
            value="`fria`, `sarcastica`, `analitica`, `minimalista`, `toxica`, `wholesome`, `gamer`, `intelectual`, `gen_z`, `filosofica`, `memetica`, `latina`, `personalizada`",
            inline=False
        )
        
        embed.add_field(
            name="🚀 Cómo empezar",
            value="1. `c.observar #canal` - Para que aprenda del canal\n2. `c.personalidad <tipo>` - Elegir personalidad\n3. `c.ensenar <palabra> <significado>` - Enseñar vocabulario",
            inline=False
        )
        
        await ctx.send(embed=embed)
    
    async def config_text(self, ctx):
        """Configuración actualizada"""
        cursor = self.conn.cursor()
        
        # Canal observado
        cursor.execute('''
            SELECT canal_fuente FROM canal_observacion 
            WHERE guild_id = ? AND activo = 1
        ''', (ctx.guild.id,))
        canal_obs = cursor.fetchone()
        
        # Personalidad personalizada
        personalidad_info = self.personalidades[self.personalidad_actual]['prompt'][:100]
        if self.personalidad_actual == "personalizada":
            cursor.execute('''
                SELECT tono_general FROM personalidad_personalizada 
                WHERE guild_id = ? 
                ORDER BY fecha_actualizacion DESC LIMIT 1
            ''', (ctx.guild.id,))
            tono = cursor.fetchone()
            if tono:
                personalidad_info = f"Personalizada - Tono: {tono[0]}"
        
        embed = discord.Embed(
            title="⚙️ Configuración Actual",
            color=0x2b2d31
        )
        embed.add_field(name="🎭 Personalidad", value=f"{self.personalidad_actual}\n{personalidad_info}...", inline=False)
        embed.add_field(name="📝 Prefijo comandos", value="`c.`", inline=True)
        embed.add_field(name="👁️ Canal observado", value=f"<#{canal_obs[0]}>" if canal_obs else "Ninguno", inline=True)
        embed.add_field(name="📖 Vocabulario", value=f"{len(self.palabras_aprendidas)} palabras", inline=True)
        embed.add_field(name="🎯 Prob. respuesta", value=f"{self.probabilidad_respuesta*100:.1f}%", inline=True)
        embed.add_field(name="😮 Prob. reacción", value=f"{self.probabilidad_reaccion*100:.1f}%", inline=True)
        embed.add_field(name="❓ Prob. pregunta", value=f"{self.probabilidad_pregunta_palabra*100:.1f}%", inline=True)
        embed.add_field(name="⏰ Cooldown", value="45 segundos", inline=True)
        embed.add_field(name="🔑 API Keys", value=f"{len(self.api_keys)} configuradas", inline=True)
        embed.add_field(name="🚀 Estado", value="Activo y aprendiendo", inline=True)
        
        await ctx.send(embed=embed)
    
    # Manejo de errores para comandos de texto
    async def on_command_error(self, ctx, error):
        if isinstance(error, commands.CommandNotFound):
            return
        elif isinstance(error, commands.MissingPermissions):
            await ctx.send("❌ No tienes permisos para usar este comando")
        elif isinstance(error, commands.MissingRequiredArgument):
            await ctx.send(f"❌ Faltan argumentos. Usa `c.help` para ver la sintaxis correcta")
        elif isinstance(error, commands.BadArgument):
            await ctx.send(f"❌ Argumento inválido. Usa `c.help` para más información")
        else:
            print(f"❌ Error en comando: {error}")
            await ctx.send("❌ Ocurrió un error al ejecutar el comando")

def main():
    print("🤖 Iniciando MomosBot Enhanced...")
    
    # REEMPLAZA CON TUS TOKENS REALES
    DISCORD_TOKEN = "TU_DISCORD_BOT_TOKEN_AQUI"
    GROQ_API_KEYS = [
        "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",
        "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",  # Opcional: más keys para más requests
        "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",  # Opcional
    ]
    
    # Verificación de tokens
    if "TU_DISCORD_BOT_TOKEN" in DISCORD_TOKEN:
        print("❌ Error: Necesitas configurar tu token de Discord")
        print("1. Ve a https://discord.com/developers/applications")
        print("2. Crea una nueva aplicación o selecciona una existente")
        print("3. Ve a 'Bot' y copia el token")
        print("4. Reemplaza 'TU_DISCORD_BOT_TOKEN_AQUI' con tu token real")
        return
    
    if "TU_GROQ_API_KEY" in GROQ_API_KEYS[0]:
        print("❌ Error: Necesitas configurar tus API keys de Groq")
        print("\n📝 Instrucciones:")
        print("1. Ve a https://console.groq.com/keys")
        print("2. Crea una nueva API key")
        print("3. Reemplaza 'TU_GROQ_API_KEY_1' con tu key real")
        print("4. (Opcional) Agrega más keys para más requests por minuto")
        return
    
    print("\n🎯 Funcionalidades principales:")
    print("📖 APRENDIZAJE: El bot pregunta por palabras desconocidas y las guarda")
    print("🎭 PERSONALIDADES: 13 tipos diferentes + personalidad personalizada")
    print("🧠 ADAPTACIÓN: Crea personalidad única basada en el canal observado")
    print("💬 COMANDOS: Tanto texto (c.comando) como slash (/comando)")
    print("📊 MEMORIA: Guarda historial y estadísticas en base de datos SQLite")
    
    print("\n✨ Nuevas características:")
    print("✅ Pregunta automáticamente por palabras que no conoce")
    print("✅ Los usuarios pueden enseñarle vocabulario con c.ensenar")
    print("✅ Personalidad 'personalizada' que se adapta al estilo del canal")
    print("✅ 13 personalidades diferentes (incluye toxica, gamer, gen_z, etc.)")
    print("✅ Análisis avanzado de tono y vocabulario del canal")
    print("✅ Historial de conversaciones para mejor contexto")
    print("✅ Estadísticas detalladas de aprendizaje y uso\n")
    
    bot = ChatGurt(GROQ_API_KEYS, DISCORD_TOKEN)
    
    try:
        bot.run(DISCORD_TOKEN)
    except discord.LoginFailure:
        print("❌ Token de Discord inválido. Verifica tu token.")
    except Exception as e:
        print(f"❌ Error ejecutando el bot: {e}")
    finally:
        if hasattr(bot, 'conn'):
            bot.conn.close()

if __name__ == "__main__":
    main()