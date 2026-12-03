import os
import random
import asyncio
import logging
import gc
import urllib.request
import io
from functools import wraps
from dotenv import load_dotenv
from PIL import Image, ImageDraw, ImageFont, ImageFilter
from pyrogram import Client, filters, enums
from pyrogram.errors import UserNotParticipant, ChatAdminRequired
from pyrogram.types import Message, InlineKeyboardMarkup, InlineKeyboardButton, CallbackQuery
from pytgcalls import PyTgCalls
from pytgcalls.types import MediaStream, AudioQuality, Update
from pytgcalls import filters as fl
import yt_dlp
from yt_dlp.utils import DownloadError

# Setup Logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger("MJXMusicBot")

load_dotenv()

API_ID = int(os.getenv("31116497"))
API_HASH = os.getenv("18e89d99fa6e8827c6dfa67be0c48730")
BOT_TOKEN = os.getenv("9037174503:AAGjNX_sUTDWEZ2TWi1_jCpWL2ei7IyMqGI")
SESSION_STRING = os.getenv("SESSION_STRING")

MUST_JOIN_CHANNEL = "Cj_vishu10"
CHANNEL_URL = "https://t.me/Cj_vishu10"
OWNER_USERNAME = "I_Solitudeguy"
START_IMAGE = "welcome.jpg"

bot = Client("MJXMusicBot", api_id=API_ID, api_hash=API_HASH, bot_token=BOT_TOKEN)
assistant = Client("MJXAssistant", api_id=API_ID, api_hash=API_HASH, session_string=SESSION_STRING)
call_py = PyTgCalls(assistant)

QUEUES = {}
LOOP_MODE = {}
PAUSED_STATE = {}
PROGRESS_TASKS = {}

EQ_FRAMES = ["▂▄▆█▆▄▂", "▄▆█▄▂▆█", "▆█▂▄▆█▄", "█▄▆▂█▆▂", "▄▂▆█▄▆▂"]

# ==========================================
# 1. UTILITY & VALIDATION FUNCTIONS
# ==========================================
def format_time(seconds: int) -> str:
    if not seconds or seconds <= 0:
        return "00:00"
    mins, secs = divmod(int(seconds), 60)
    hours, mins = divmod(mins, 60)
    return f"{hours:02d}:{mins:02d}:{secs:02d}" if hours > 0 else f"{mins:02d}:{secs:02d}"

async def is_admin(chat_id: int, user_id: int) -> bool:
    try:
        member = await bot.get_chat_member(chat_id, user_id)
        return member.status in [enums.ChatMemberStatus.ADMINISTRATOR, enums.ChatMemberStatus.OWNER]
    except Exception:
        return False

async def is_user_joined(user_id: int) -> bool:
    try:
        member = await bot.get_chat_member(MUST_JOIN_CHANNEL, user_id)
        return member.status not in [enums.ChatMemberStatus.BANNED, enums.ChatMemberStatus.LEFT]
    except UserNotParticipant:
        return False
    except Exception:
        return True

# ==========================================
# 2. NON-BLOCKING UI & HUD GENERATION (WITH THUMBNAIL)
# ==========================================
def generate_neon_card_sync(title: str, duration: str, requester: str, thumbnail_url: str, output_path: str):
    """Synchronous image generation with YouTube Thumbnail (runs in a thread)."""
    W, H = 900, 360
    bg = Image.new("RGBA", (W, H), (12, 14, 24, 255))
    draw = ImageDraw.Draw(bg)

    # Glow effects
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(glow)
    gdraw.ellipse((-80, -80, 320, 320), fill=(0, 230, 255, 90))
    gdraw.ellipse((580, 60, 980, 440), fill=(255, 45, 145, 90))
    glow = glow.filter(ImageFilter.GaussianBlur(65))
    bg = Image.alpha_composite(bg, glow)

    # Glass Panel
    panel = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    pdraw = ImageDraw.Draw(panel)
    pdraw.rounded_rectangle((30, 30, W - 30, H - 30), radius=28, fill=(22, 26, 42, 210), outline=(0, 240, 255, 160), width=3)
    bg = Image.alpha_composite(bg, panel)

    draw = ImageDraw.Draw(bg)
    font_lg = ImageFont.load_default()

    # Header Badge
    draw.rounded_rectangle((60, 55, 310, 95), radius=14, fill=(0, 230, 255, 40), outline=(0, 230, 255, 200), width=2)
    draw.text((80, 68), "MJX STUDIO ENGINE • 320KBPS", fill=(0, 245, 255, 255), font=font_lg)

    # Spectrum Bars (Left side)
    bar_x = 60
    for h in [35, 70, 50, 95, 65, 85, 40, 90, 55]:
        draw.rounded_rectangle((bar_x, 220 - h, bar_x + 12, 220), radius=6, fill=(255, 65, 160, 255) if h > 70 else (0, 230, 255, 255))
        bar_x += 22

    # --- FETCH & PASTE YOUTUBE THUMBNAIL (Right Side) ---
    if thumbnail_url:
        try:
            # Download thumbnail using urllib (built-in)
            req = urllib.request.Request(thumbnail_url, headers={'User-Agent': 'Mozilla/5.0'})
            with urllib.request.urlopen(req, timeout=10) as response:
                thumb_data = response.read()
            
            thumb_img = Image.open(io.BytesIO(thumb_data)).convert("RGBA")
            
            # Resize and crop to square (200x200)
            thumb_size = 200
            thumb_img = thumb_img.resize((thumb_size, thumb_size), Image.Resampling.LANCZOS)
            
            # Create rounded mask
            mask = Image.new("L", (thumb_size, thumb_size), 0)
            ImageDraw.Draw(mask).rounded_rectangle((0, 0, thumb_size, thumb_size), radius=20, fill=255)
            
            # Coordinates for thumbnail placement
            thumb_x, thumb_y = 640, 80
            
            # Paste the thumbnail onto the background
            bg.paste(thumb_img, (thumb_x, thumb_y), mask=mask)
            
            # Draw a neon border around the thumbnail
            draw.rounded_rectangle((thumb_x, thumb_y, thumb_x + thumb_size, thumb_y + thumb_size), radius=20, outline=(0, 240, 255, 255), width=3)
            
        except Exception as e:
            logger.error(f"Failed to load thumbnail: {e}")

    # Track Info Text (Left Side)
    clean_title = title[:35] + ("..." if len(title) > 35 else "")
    draw.text((60, 125), "NOW STREAMING", fill=(160, 175, 210, 255), font=font_lg)
    draw.text((60, 155), clean_title.upper(), fill=(255, 255, 255, 255), font=font_lg)
    draw.text((60, 195), f"DURATION: {duration} | CHANNEL: @{MUST_JOIN_CHANNEL}", fill=(0, 240, 255, 255), font=font_lg)

    # Bottom Glass Bar
    draw.line((60, 265, W - 60, 265), fill=(255, 255, 255, 40), width=2)
    draw.text((60, 285), "LIVE VC AUDIO • AUTO-SYNC TIMELAMP", fill=(180, 190, 220, 255), font=font_lg)
    draw.text((W - 260, 285), f"OWNER: @{OWNER_USERNAME}", fill=(255, 100, 180, 255), font=font_lg)

    bg.convert("RGB").save(output_path, "PNG")
    return output_path

async def generate_neon_card_async(title: str, duration: str, requester: str, thumbnail_url: str, output_path: str):
    """Runs image generation in a background thread."""
    return await asyncio.to_thread(generate_neon_card_sync, title, duration, requester, thumbnail_url, output_path)

def build_animated_hud(elapsed: int, total: int, frame_idx: int, is_paused: bool) -> str:
    eq = "⏸ PAUSED ──" if is_paused else f"🎚 `{EQ_FRAMES[frame_idx % len(EQ_FRAMES)]}`"
    if not total or total <= 0:
        return f"{eq}\n🔴 `LIVE STREAM` ━━━━━━━━━━"
    ratio = min(max(elapsed / total, 0.0), 1.0)
    length = 12
    pos = int(ratio * length)
    bar = "━" * pos + "🔘" + "─" * (length - pos)
    return f"{eq}\n⏱ `{format_time(elapsed)}` {bar} `{format_time(total)}`"

async def animate_now_playing(chat_id: int, msg: Message, track: dict):
    total_sec = track.get("duration_sec", 0)
    elapsed = 0
    frame_idx = 0

    while chat_id in QUEUES and QUEUES[chat_id] and QUEUES[chat_id][0]["url"] == track["url"]:
        await asyncio.sleep(3) 
        is_paused = PAUSED_STATE.get(chat_id, False)
        if not is_paused:
            elapsed += 3
            frame_idx += 1

        if total_sec > 0 and elapsed >= total_sec:
            break

        try:
            hud = build_animated_hud(elapsed, total_sec, frame_idx, is_paused)
            caption = f"✨ **MJX LIVE HUD**\n━━━━━━━━━━━━━━━━━━━━━━\n🎵 **Track:** [{track['title']}]({track['webpage_url']})\n{hud}\n👤 **Req by:** {track['requester']}\n━━━━━━━━━━━━━━━━━━━━━━"
            await msg.edit_caption(caption=caption, reply_markup=get_player_buttons(chat_id))
        except Exception:
            pass

# ==========================================
# 3. BUTTONS & MARKUPS
# ==========================================
def get_force_join_markup():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🥀 Join Channel • ll Alfaaz-E-Dil ll", url=CHANNEL_URL)],
        [InlineKeyboardButton("⚡ Unlock & Verify Access ✅", callback_data="mjx_check_join")],
    ])

def get_start_buttons(bot_username: str):
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("⚡ Add MJX Music To Group", url=f"https://t.me/{bot_username}?startgroup=true")],
        [InlineKeyboardButton("👑 Owner", url=f"https://t.me/{OWNER_USERNAME}"), InlineKeyboardButton("🥀 Channel", url=CHANNEL_URL)],
        [InlineKeyboardButton("🎛️ Interactive Command Menu", callback_data="mjx_help")],
    ])

def get_player_buttons(chat_id: int):
    is_paused = PAUSED_STATE.get(chat_id, False)
    play_pause_btn = InlineKeyboardButton("▶️ Resume", callback_data="mjx_resume") if is_paused else InlineKeyboardButton("⏸ Pause", callback_data="mjx_pause")
    loop_label = "🔁 Loop: ON" if LOOP_MODE.get(chat_id, False) else "🔁 Loop: OFF"

    return InlineKeyboardMarkup([
        [play_pause_btn, InlineKeyboardButton("⏭ Skip", callback_data="mjx_skip"), InlineKeyboardButton("⏹ Stop", callback_data="mjx_stop")],
        [InlineKeyboardButton(loop_label, callback_data="mjx_loop"), InlineKeyboardButton("📋 Queue", callback_data="mjx_queue")],
        [InlineKeyboardButton("🥀 Channel", url=CHANNEL_URL), InlineKeyboardButton("👑 Owner", url=f"https://t.me/{OWNER_USERNAME}")],
    ])

# ==========================================
# 4. FAST SEARCH ENGINE & QUEUE MANAGER
# ==========================================
def extract_audio_sync(query: str):
    """Synchronous extraction with Thumbnail URL."""
    ydl_opts = {
        "format": "bestaudio/best",
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "default_search": "ytsearch1",
        "extract_flat": False,
    }
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(query, download=False)
            if "entries" in info:
                info = info["entries"][0]
            return {
                "title": info.get("title", "Unknown Track")[:45],
                "url": info["url"],
                "duration_sec": info.get("duration", 0),
                "duration_str": format_time(info.get("duration", 0)),
                "webpage_url": info.get("webpage_url", CHANNEL_URL),
                "thumbnail_url": info.get("thumbnail", None), # <--- ADDED THUMBNAIL URL
            }
    except DownloadError:
        return None

async def extract_audio_async(query: str):
    return await asyncio.to_thread(extract_audio_sync, query)

async def play_next(chat_id: int):
    if chat_id in PROGRESS_TASKS:
        PROGRESS_TASKS[chat_id].cancel()
        del PROGRESS_TASKS[chat_id]

    if chat_id in QUEUES and len(QUEUES[chat_id]) > 0:
        track = QUEUES[chat_id][0]
        
        if LOOP_MODE.get(chat_id, False):
            QUEUES[chat_id].append(QUEUES[chat_id].pop(0))
            track = QUEUES[chat_id][0]

        try:
            await call_py.join_group_call(chat_id, MediaStream(track["url"], audio_parameters=AudioQuality.HIGH))
            PAUSED_STATE[chat_id] = False
            
            # Generate Card with Thumbnail in background
            card_path = f"now_playing_{chat_id}.png"
            await generate_neon_card_async(
                track["title"], 
                track["duration_str"], 
                track["requester"], 
                track.get("thumbnail_url"), # Pass the thumbnail url
                card_path
            )
            
            hud = build_animated_hud(0, track["duration_sec"], 0, False)
            caption = f"✨ **MJX LIVE HUD**\n━━━━━━━━━━━━━━━━━━━━━━\n🎵 **Track:** [{track['title']}]({track['webpage_url']})\n{hud}\n👤 **Req by:** {track['requester']}\n━━━━━━━━━━━━━━━━━━━━━━"
            
            msg = await bot.send_photo(chat_id, photo=card_path, caption=caption, reply_markup=get_player_buttons(chat_id))
            PROGRESS_TASKS[chat_id] = asyncio.create_task(animate_now_playing(chat_id, msg, track))
            
            try: os.remove(card_path)
            except: pass
            gc.collect()
            
        except Exception as e:
            logger.error(f"Failed to play next track: {e}")
            await bot.send_message(chat_id, f"❌ **Error playing track:** `{e}`")
    else:
        try:
            await call_py.leave_group_call(chat_id)
            await bot.send_message(chat_id, "⏹ **Queue finished. Leaving Voice Chat.**")
        except Exception:
            pass
        QUEUES.pop(chat_id, None)
        PAUSED_STATE.pop(chat_id, None)
        LOOP_MODE.pop(chat_id, None)

@call_py.on_update(fl.stream_end())
async def stream_end_handler(_, update: Update):
    await play_next(update.chat_id)

# ==========================================
# 5. FAST ANIMATION & HANDLERS
# ==========================================
async def animate_search_emoji(status_msg: Message, query: str):
    short_query = (query[:18] + '...') if len(query) > 18 else query
    frames = [
        f"🔍 **MJX Engine:** Searching `{short_query}`...\n`[■■□□□□□□□□]` 20%",
        f"⚙️ **MJX Engine:** Extracting stream...\n`[■■■■■□□□□□]` 50%",
        f"📥 **MJX Engine:** Buffering audio...\n`[■■■■■■■■□□]` 80%",
        f"🎧 **MJX Engine:** Ready to Play! 🎵\n`[■■■■■■■■■■]` 100%"
    ]
    for frame in frames:
        try:
            await status_msg.edit_text(frame)
            await asyncio.sleep(0.4)
        except: pass

def force_subscribe(func):
    @wraps(func)
    async def wrapper(client, update):
        user = update.from_user
        if not user: return
        if not await is_user_joined(user.id):
            text = f"🔐 **MJX Security Gate — Access Locked**\n\nHey {user.mention}, join **ll Alfaaz-E-Dil ll** to unlock all music features."
            if isinstance(update, Message):
                return await update.reply_text(text, reply_markup=get_force_join_markup(), disable_web_page_preview=True)
            elif isinstance(update, CallbackQuery):
                await update.answer("🔒 Join @Cj_vishu10 first!", show_alert=True)
                return await update.message.reply_text(text, reply_markup=get_force_join_markup(), disable_web_page_preview=True)
        return await func(client, update)
    return wrapper

@bot.on_message(filters.command("start") & filters.private)
@force_subscribe
async def start_handler(client: Client, message: Message):
    bot_username = (await bot.get_me()).username
    welcome_text = (
        f"<b>✨ Welcome to MJX Music Studio, {message.from_user.mention}!</b>\n\n"
        f"<i>Your ultimate destination for high-quality voice chat streaming.</i>\n\n"
        f"<b>🎛️ Features:</b>\n"
        f"┣ 🔊 <b>Hi-Fi Audio:</b> 320kbps streaming\n"
        f"┣ 🚀 <b>Auto-Play:</b> Seamless queue transitions\n"
        f"┣ 🎨 <b>Neon HUD:</b> Live animated progress cards\n"
        f"┗ 🛡️ <b>Admin Controls:</b> Restrict commands to admins\n\n"
        f"<b>💡 How to use:</b>\n"
        f"Add me to your group and use <code>/play [song name]</code> to start the vibe!"
    )
    try:
        await message.reply_photo(photo=START_IMAGE, caption=welcome_text, reply_markup=get_start_buttons(bot_username), parse_mode=enums.ParseMode.HTML)
    except Exception:
        await message.reply_text(welcome_text, reply_markup=get_start_buttons(bot_username), parse_mode=enums.ParseMode.HTML)

@bot.on_message(filters.command("play") & filters.group)
@force_subscribe
async def play_handler(client: Client, message: Message):
    chat_id = message.chat.id
    if len(message.command) < 2:
        return await message.reply_text("⚠️ **Usage:** `/play Shape of You` or `/play <YouTube URL>`")
    
    query = " ".join(message.command[1:])
    status_msg = await message.reply_text("🔍 **MJX Engine:** Initializing...")
    
    anim_task = asyncio.create_task(animate_search_emoji(status_msg, query))
    search_task = asyncio.create_task(extract_audio_async(query))
    
    track_info = await search_task
    await anim_task
    
    if not track_info:
        return await status_msg.edit_text("❌ **Error:** Could not find or extract audio. Please try a different link.")
    
    track_info["requester"] = message.from_user.mention
    
    if chat_id not in QUEUES:
        QUEUES[chat_id] = []
    
    QUEUES[chat_id].append(track_info)
    await status_msg.delete()
    
    if len(QUEUES[chat_id]) == 1:
        try: await assistant.join_chat(chat_id)
        except: pass
        await play_next(chat_id)
    else:
        await message.reply_text(f"✅ **Added to Queue (#{len(QUEUES[chat_id])-1})**\n🎵 **Track:** {track_info['title']}")

@bot.on_message(filters.command(["pause", "resume", "skip", "stop"]) & filters.group)
async def admin_commands_handler(client: Client, message: Message):
    if not await is_admin(message.chat.id, message.from_user.id):
        return await message.reply_text("❌ **Admin only command.**")
    
    chat_id = message.chat.id
    cmd = message.command[0]

    if cmd == "pause":
        try:
            await call_py.pause_stream(chat_id)
            PAUSED_STATE[chat_id] = True
            await message.reply_text("⏸ **Playback Paused**")
        except Exception: await message.reply_text("❌ Nothing is playing.")

    elif cmd == "resume":
        try:
            await call_py.resume_stream(chat_id)
            PAUSED_STATE[chat_id] = False
            await message.reply_text("▶️ **Playback Resumed**")
        except Exception: await message.reply_text("❌ Nothing is paused.")

    elif cmd == "skip":
        if chat_id in QUEUES and len(QUEUES[chat_id]) > 0:
            QUEUES[chat_id].pop(0)
            await play_next(chat_id)
            await message.reply_text("⏭ **Skipped.**")
        else: await message.reply_text("❌ Queue is empty.")

    elif cmd == "stop":
        QUEUES[chat_id] = []
        await play_next(chat_id)
        await message.reply_text("⏹ **Stopped and cleared.**")

# ==========================================
# 6. CALLBACK QUERY HANDLER
# ==========================================
@bot.on_callback_query()
async def callback_handler(client: Client, callback: CallbackQuery):
    data = callback.data
    chat_id = callback.message.chat.id if callback.message else None

    if data == "mjx_check_join":
        if await is_user_joined(callback.from_user.id):
            await callback.message.delete()
            await callback.message.reply_text("✅ **Access Granted!**")
            await start_handler(client, callback.message)
        else:
            await callback.answer("❌ You haven't joined yet!", show_alert=True)
            
    elif data == "mjx_help":
        await callback.message.edit_text("🎛️ **Commands:**\n`/play` `/pause` `/resume` `/skip` `/stop`\n*(Admin commands require admin privileges)*")
        await callback.answer()

    elif data in ["mjx_pause", "mjx_resume", "mjx_skip", "mjx_stop", "mjx_loop"]:
        if not await is_admin(chat_id, callback.from_user.id):
            return await callback.answer("❌ Only admins can use these controls!", show_alert=True)

        if data == "mjx_pause":
            await call_py.pause_stream(chat_id)
            PAUSED_STATE[chat_id] = True
            await callback.message.edit_reply_markup(reply_markup=get_player_buttons(chat_id))
            await callback.answer("⏸ Paused")

        elif data == "mjx_resume":
            await call_py.resume_stream(chat_id)
            PAUSED_STATE[chat_id] = False
            await callback.message.edit_reply_markup(reply_markup=get_player_buttons(chat_id))
            await callback.answer("▶️ Resumed")

        elif data == "mjx_skip":
            if chat_id in QUEUES and len(QUEUES[chat_id]) > 0:
                QUEUES[chat_id].pop(0)
                await callback.message.delete()
                await play_next(chat_id)
                await callback.answer("⏭ Skipped")
            else: await callback.answer("❌ Queue empty", show_alert=True)

        elif data == "mjx_stop":
            QUEUES[chat_id] = []
            await callback.message.delete()
            await play_next(chat_id)
            await callback.answer("⏹ Stopped")

        elif data == "mjx_loop":
            LOOP_MODE[chat_id] = not LOOP_MODE.get(chat_id, False)
            await callback.message.edit_reply_markup(reply_markup=get_player_buttons(chat_id))
            await callback.answer(f"🔁 Loop is now {'ON' if LOOP_MODE[chat_id] else 'OFF'}")

    elif data == "mjx_queue" and chat_id:
        if chat_id not in QUEUES or len(QUEUES[chat_id]) <= 1:
            await callback.answer("📋 Queue is empty.", show_alert=True)
            return
        q_text = "📋 **Up Next:**\n\n"
        for i, track in enumerate(QUEUES[chat_id][1:], start=1):
            q_text += f"{i}. {track['title']} (Req: {track['requester']})\n"
        await callback.answer(q_text, show_alert=True)

# ==========================================
# 7. STARTUP
# ==========================================
async def main():
    logger.info("Starting MJX Music Bot...")
    await bot.start()
    await assistant.start()
    await call_py.start()
    logger.info("Bot, Assistant, and PyTgCalls started successfully!")
    
    await asyncio.Event().wait()

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        logger.info("Bot stopped.")