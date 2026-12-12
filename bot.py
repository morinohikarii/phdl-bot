#!/usr/bin/env python3
"""PornHub downloader Telegram bot — stdlib only + yt-dlp binary.

User sends a pornhub.com link -> bot shows the available qualities with
their sizes as buttons -> user picks one -> bot downloads that quality
and sends it back in chat (with thumbnail + duration + size, generated
locally — the local Bot API server does not compute them).

Features: 4 languages (fa/en/ru/zh, auto-detected + /language picker),
optional forced channel join (REQUIRED_CHANNEL, empty = disabled),
quality choice, up to ~1900 MB via a local Bot API server (api_base.txt
+ max_mb.txt).

Setup:
  token.txt next to this file (chmod 600) holds the BotFather token.
  allowed.txt (optional, one Telegram numeric id per line): if the file
  exists and is non-empty, only those users may use the bot.
  user_lang.json (auto-created): per-user language choices.
  yt-dlp must be on PATH (see install.sh); ffmpeg/ffprobe are needed
  for video thumbnails and duration.
"""
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

BASE = os.path.dirname(os.path.abspath(__file__))
TOKEN_PATH = os.path.join(BASE, "token.txt")
ALLOWED_PATH = os.path.join(BASE, "allowed.txt")
COOKIES_PATH = os.path.join(BASE, "cookies.txt")
API_BASE_PATH = os.path.join(BASE, "api_base.txt")
MAX_MB_PATH = os.path.join(BASE, "max_mb.txt")
LANG_PATH = os.path.join(BASE, "user_lang.json")
PENDING_PATH = os.path.join(BASE, "pending.json")
USERS_PATH = os.path.join(BASE, "users.json")
CHANNELS_PATH = os.path.join(BASE, "channels.json")
TMPDIR = os.path.join(BASE, "dl")
DEFAULT_MAX_MB = 48          # Telegram Bot API cap via api.telegram.org
UPLOAD_TIMEOUT = 900

# Forced channel join: the bot's own permanent channel. On first run it
# is seeded into channels.json (target 0 = permanent); extra promo
# channels with a member goal are added by the admin with /addchannel.
REQUIRED_CHANNEL = "@TunnelifyChannel"

# Admin-only broadcast (/broadcast, /stats): Mori's Telegram numeric id.
ADMIN_IDS = {6701688113}

# Donation addresses (public — shown in /start via the Donate button
# and in the GitHub README).
DONATE_TRON = "TFpP1DWfTKLVjNRLkz8hQGaNUp7XRPuk9g"
DONATE_TON = "UQAvj384oQ59SNXKJcS204zKLzqle-n4W5sWbmZ7Ujsm1XC1"

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0 Safari/537.36")

LANGS = {"fa": "🇮🇷 فارسی", "en": "🇬🇧 English",
         "ru": "🇷🇺 Русский", "zh": "🇨🇳 中文"}

STRINGS = {
"fa": {
 "start": "👋 لینک ویدیوی PornHub رو بفرست؛ کیفیت‌ها رو با حجمشون نشونت می‌دم و هر کدوم رو خواستی دانلود می‌کنم.\n\n📦 سقف ارسال: {cap}\n⚠️ بعضی ویدیوها (نیازمند ورود/تأیید سن) ممکنه دانلود نشن.",
 "need_link": "🔗 یه لینک معتبر PornHub بفرست.",
 "only_pornhub": "❌ فقط لینک pornhub.com پشتیبانی می‌شه.",
 "private": "⛔ این ربات خصوصیه.",
 "checking": "🔍 در حال بررسی ویدیو…",
 "info_fail": "❌ نتونستم اطلاعات ویدیو رو بگیرم. لینک رو چک کن؛ بعضی ویدیوها نیازمند ورود یا تأیید سن هستن.",
 "choose": "🎬 {title}\n⏱ {mins}:{secs:02d}\n\nکیفیت رو انتخاب کن:",
 "too_big": "⚠️ بالاتر از سقف ارسال: {big}",
 "merged_only": "فقط یه گزینه‌ی ترکیبی موجوده — کیفیت رو انتخاب کن:",
 "downloading": "⏳ در حال دانلود {h}…\n🎬 {title}",
 "fallback": "ℹ️ کیفیت {want}p الان در دسترس نبود؛ {got} دانلود می‌شه…\n🎬 {title}",
 "sending": "📤 در حال ارسال…",
 "download_fail": "❌ دانلود نشد — لینک رو چک کن؛ بعضی ویدیوها نیازمند ورود یا تأیید سن هستن.",
 "too_big_file": "❌ حجم فایل از سقف ارسال بیشتر شد.",
 "send_fail": "❌ ارسال به تلگرام ناموفق بود (احتمالاً حجم فایل).",
 "expired": "⏰ این انتخاب منقضی شده؛ لینک رو دوباره بفرست.",
 "error": "❌ یه خطا پیش اومد، دوباره امتحان کن.",
 "join": "برای استفاده از ربات، اول در کانال‌های زیر عضو شو 👇",
 "join_btn": "📢 عضویت در {ch}",
 "checkjoin_btn": "✅ عضو شدم",
 "not_joined": "❌ هنوز عضو نشدی.",
 "joined_ok": "✅ عضویت تأیید شد! حالا لینک رو بفرست.",
 "ch_added": "✅ کانال {ch} اضافه شد — هدف: {target} عضو (الان: {count}).",
 "ch_added_perm": "✅ کانال {ch} اضافه شد (بدون هدف — دائمی).",
 "ch_exists": "⚠️ کانال {ch} قبلاً توی لیسته.",
 "ch_not_admin": "❌ ربات ادمین کانال {ch} نیست — اول ربات رو ادمین اون کانال کن بعد اضافه‌ش کن.",
 "ch_not_found": "❌ کانال {ch} پیدا نشد — یوزرنیم رو چک کن.",
 "ch_removed": "✅ کانال {ch} حذف شد.",
 "ch_not_in_list": "❌ کانال {ch} توی لیست نیست.",
 "ch_usage": "📝 استفاده:\n/addchannel @username [هدف]\nمثال: /addchannel @mychannel 500\n(بدون هدف = دائمی)",
 "ch_list": "📢 کانال‌های جوین اجباری:\n{lines}\n\nحذف: /delchannel @username",
 "ch_line_goal": "• {ch} — ‏{count}/{target} عضو",
 "ch_line_perm": "• {ch} — دائمی ({count} عضو)",
 "ch_goal_reached": "🎉 کانال {ch} به هدف {target} عضو رسید و از جوین اجباری حذف شد.",
 "ch_already_over": "⚠️ کانال {ch} همین حالا {count} عضو داره — بیشتر از هدف {target}؛ اضافه نشد.",
 "lang_pick": "🌐 زبان رو انتخاب کن:",
 "lang_set": "✅ زبان تنظیم شد.",
 "lang_btn": "🌐 زبان",
 "no_combined": "❌ برای این ویدیو کیفیت آماده‌ای پیدا نشد.",
 "merged_label": "⬇️ 720p (ترکیبی) — حجم نامشخص",
 "unknown_size": "حجم نامشخص",
 "downloading_prog": "{spin} در حال دانلود {h}…\n{bar} {pct}٪\n📦 {done} از {total}",
 "downloading_prog_unknown": "{spin} در حال دانلود {h}…\n📦 {done}",
 "uploading": "{spin} در حال ارسال…",
 "not_admin": "⛔ فقط ادمین می‌تونه این کار رو بکنه.",
 "bc_prompt": "📣 متن یا عکس تبلیغ رو بفرست:",
 "bc_preview": "👀 پیش‌نمایش:\n{preview}\n\nبه {n} نفر ارسال بشه؟",
 "bc_photo_preview": "📷 عکس + کپشن:",
 "bc_send_btn": "✅ ارسال به همه",
 "bc_cancel_btn": "❌ لغو",
 "bc_sending": "📤 در حال ارسال…",
 "bc_done": "✅ ارسال شد به {ok} نفر؛ {fail} نفر ناموفق.",
 "bc_cancelled": "❌ لغو شد.",
 "bc_no_users": "❌ هنوز کاربری ثبت نشده.",
 "bc_empty": "❌ پیام خالیه؛ متن یا عکس بفرست.",
 "stats": "👥 کاربران ربات: {n}\n{ids}",
 "admin_panel_btn": "🛠 پنل ادمین",
 "admin_panel": "🛠 پنل ادمین\nاز اینجا تبلیغ بفرست یا کانال جوین اضافه کن.",
 "bc_btn": "📣 ارسال پیام همگانی",
 "ch_btn": "📢 کانال‌های جوین اجباری",
 "stats_btn": "📊 آمار کاربران",
 "addch_btn": "➕ اضافه کردن کانال",
 "back_btn": "🔙 برگشت",
 "addch_prompt": "📢 یوزرنیم کانال رو بفرست:\nمثال: @mychannel",
 "addch_goal_prompt": "🎯 هدف چند عضو باشه؟\nعدد بفرست (مثلاً 500) — یا 0 برای دائمی.",
 "addch_bad_username": "❌ یوزرنیم درست نیست — با @ شروع می‌شه، مثل @mychannel",
 "addch_bad_goal": "❌ عدد درست بفرست (مثلاً 500 یا 0).",
 "delch_btn": "❌ حذف {ch}",
 "donate_btn": "💝 دونیت",
 "donate_text": "💝 دونیت\n\nاگه ربات به کارت اومد، می‌تونی با ترون یا تون حمایتش کنی — روی آدرس بزن تا کپی بشه:\n\n<b>ترون (TRX / USDT-TRC20):</b>\n<code>{tron}</code>\n\n<b>تون (TON):</b>\n<code>{ton}</code>",
 "rk_download": "📥 دانلود ویدیو",
 "download_prompt": "📥 لینک ویدیوی PornHub رو بفرست؛ کیفیت‌ها رو با حجمشون نشونت می‌دم.",
},
"en": {
 "start": "👋 Send me a PornHub video link; I'll show you the qualities with their sizes and download the one you pick.\n\n📦 Send limit: {cap}\n⚠️ Some videos (login/age verification required) may not download.",
 "need_link": "🔗 Send a valid PornHub link.",
 "only_pornhub": "❌ Only pornhub.com links are supported.",
 "private": "⛔ This bot is private.",
 "checking": "🔍 Checking the video…",
 "info_fail": "❌ Couldn't get the video info. Check the link; some videos need login or age verification.",
 "choose": "🎬 {title}\n⏱ {mins}:{secs:02d}\n\nChoose a quality:",
 "too_big": "⚠️ Over the send limit: {big}",
 "merged_only": "Only a merged option is available — choose a quality:",
 "downloading": "⏳ Downloading {h}…\n🎬 {title}",
 "fallback": "ℹ️ {want}p isn't available right now; downloading {got} instead…\n🎬 {title}",
 "sending": "📤 Sending…",
 "download_fail": "❌ Download failed — check the link; some videos need login or age verification.",
 "too_big_file": "❌ The file is over the send limit.",
 "send_fail": "❌ Failed to send to Telegram (probably the file size).",
 "expired": "⏰ This choice expired; send the link again.",
 "error": "❌ Something went wrong, try again.",
 "join": "To use the bot, first join the channels below 👇",
 "join_btn": "📢 Join {ch}",
 "checkjoin_btn": "✅ I've joined",
 "not_joined": "❌ You're not a member yet.",
 "joined_ok": "✅ Membership confirmed! Now send a link.",
 "ch_added": "✅ Channel {ch} added — goal: {target} members (now: {count}).",
 "ch_added_perm": "✅ Channel {ch} added (no goal — permanent).",
 "ch_exists": "⚠️ Channel {ch} is already in the list.",
 "ch_not_admin": "❌ The bot is not an admin of {ch} — make it an admin first.",
 "ch_not_found": "❌ Channel {ch} not found — check the username.",
 "ch_removed": "✅ Channel {ch} removed.",
 "ch_not_in_list": "❌ Channel {ch} is not in the list.",
 "ch_usage": "📝 Usage:\n/addchannel @username [goal]\nExample: /addchannel @mychannel 500\n(no goal = permanent)",
 "ch_list": "📢 Forced-join channels:\n{lines}\n\nRemove: /delchannel @username",
 "ch_line_goal": "• {ch} — {count}/{target} members",
 "ch_line_perm": "• {ch} — permanent ({count} members)",
 "ch_goal_reached": "🎉 Channel {ch} reached its goal of {target} members and was removed from forced join.",
 "ch_already_over": "⚠️ Channel {ch} already has {count} members — over the goal of {target}; not added.",
 "lang_pick": "🌐 Choose your language:",
 "lang_set": "✅ Language set.",
 "lang_btn": "🌐 Language",
 "no_combined": "❌ No ready quality found for this video.",
 "merged_label": "⬇️ 720p (merged) — unknown size",
 "unknown_size": "unknown size",
 "downloading_prog": "{spin} Downloading {h}…\n{bar} {pct}%\n📦 {done} of {total}",
 "downloading_prog_unknown": "{spin} Downloading {h}…\n📦 {done}",
 "uploading": "{spin} Sending…",
 "not_admin": "⛔ Only the admin can do that.",
 "bc_prompt": "📣 Send the ad text or photo:",
 "bc_preview": "👀 Preview:\n{preview}\n\nSend to {n} people?",
 "bc_photo_preview": "📷 Photo + caption:",
 "bc_send_btn": "✅ Send to all",
 "bc_cancel_btn": "❌ Cancel",
 "bc_sending": "📤 Sending…",
 "bc_done": "✅ Sent to {ok} people; {fail} failed.",
 "bc_cancelled": "❌ Cancelled.",
 "bc_no_users": "❌ No users registered yet.",
 "bc_empty": "❌ Empty message; send text or a photo.",
 "stats": "👥 Bot users: {n}\n{ids}",
 "admin_panel_btn": "🛠 Admin panel",
 "admin_panel": "🛠 Admin panel\nSend a broadcast or manage join channels from here.",
 "bc_btn": "📣 Send broadcast",
 "ch_btn": "📢 Forced-join channels",
 "stats_btn": "📊 User stats",
 "addch_btn": "➕ Add channel",
 "back_btn": "🔙 Back",
 "addch_prompt": "📢 Send the channel username:\nExample: @mychannel",
 "addch_goal_prompt": "🎯 How many members is the goal?\nSend a number (e.g. 500) — or 0 for permanent.",
 "addch_bad_username": "❌ Bad username — it starts with @, e.g. @mychannel",
 "addch_bad_goal": "❌ Send a valid number (e.g. 500 or 0).",
 "delch_btn": "❌ Remove {ch}",
 "donate_btn": "💝 Donate",
 "donate_text": "💝 Donate\n\nIf this bot is useful to you, you can support it with TRON or TON — tap an address to copy it:\n\n<b>TRON (TRX / USDT-TRC20):</b>\n<code>{tron}</code>\n\n<b>TON:</b>\n<code>{ton}</code>",
 "rk_download": "📥 Download video",
 "download_prompt": "📥 Send the PornHub video link and I'll show the qualities with their sizes.",
},
"ru": {
 "start": "👋 Пришли мне ссылку на видео PornHub — я покажу качества с размерами, а ты выберешь нужное.\n\n📦 Лимит отправки: {cap}\n⚠️ Некоторые видео (нужен вход/подтверждение возраста) могут не скачиваться.",
 "need_link": "🔗 Пришли действующую ссылку PornHub.",
 "only_pornhub": "❌ Поддерживаются только ссылки pornhub.com.",
 "private": "⛔ Этот бот приватный.",
 "checking": "🔍 Проверяю видео…",
 "info_fail": "❌ Не удалось получить информацию о видео. Проверь ссылку: некоторым видео нужны вход или подтверждение возраста.",
 "choose": "🎬 {title}\n⏱ {mins}:{secs:02d}\n\nВыбери качество:",
 "too_big": "⚠️ Превышает лимит отправки: {big}",
 "merged_only": "Доступен только составной вариант — выбери качество:",
 "downloading": "⏳ Скачиваю {h}…\n🎬 {title}",
 "fallback": "ℹ️ Качество {want}p сейчас недоступно; скачиваю {got}…\n🎬 {title}",
 "sending": "📤 Отправляю…",
 "download_fail": "❌ Не удалось скачать — проверь ссылку; некоторым видео нужны вход или подтверждение возраста.",
 "too_big_file": "❌ Файл превышает лимит отправки.",
 "send_fail": "❌ Не удалось отправить в Telegram (вероятно, размер файла).",
 "expired": "⏰ Этот выбор устарел; пришли ссылку ещё раз.",
 "error": "❌ Что-то пошло не так, попробуй ещё раз.",
 "join": "Чтобы пользоваться ботом, сначала вступи в каналы ниже 👇",
 "join_btn": "📢 Вступить в {ch}",
 "checkjoin_btn": "✅ Я подписался",
 "not_joined": "❌ Ты ещё не подписан.",
 "joined_ok": "✅ Подписка подтверждена! Теперь пришли ссылку.",
 "ch_added": "✅ Канал {ch} добавлен — цель: {target} подписчиков (сейчас: {count}).",
 "ch_added_perm": "✅ Канал {ch} добавлен (без цели — навсегда).",
 "ch_exists": "⚠️ Канал {ch} уже в списке.",
 "ch_not_admin": "❌ Бот не админ канала {ch} — сначала сделай его админом.",
 "ch_not_found": "❌ Канал {ch} не найден — проверь имя.",
 "ch_removed": "✅ Канал {ch} удалён.",
 "ch_not_in_list": "❌ Канала {ch} нет в списке.",
 "ch_usage": "📝 Использование:\n/addchannel @username [цель]\nПример: /addchannel @mychannel 500\n(без цели = навсегда)",
 "ch_list": "📢 Каналы обязательной подписки:\n{lines}\n\nУдалить: /delchannel @username",
 "ch_line_goal": "• {ch} — {count}/{target} подписчиков",
 "ch_line_perm": "• {ch} — навсегда ({count} подписчиков)",
 "ch_goal_reached": "🎉 Канал {ch} достиг цели в {target} подписчиков и убран из обязательной подписки.",
 "ch_already_over": "⚠️ У канала {ch} уже {count} подписчиков — больше цели {target}; не добавлен.",
 "lang_pick": "🌐 Выбери язык:",
 "lang_set": "✅ Язык установлен.",
 "lang_btn": "🌐 Язык",
 "no_combined": "❌ Для этого видео не найдено готового качества.",
 "merged_label": "⬇️ 720p (составной) — размер неизвестен",
 "unknown_size": "размер неизвестен",
 "downloading_prog": "{spin} Скачиваю {h}…\n{bar} {pct}%\n📦 {done} из {total}",
 "downloading_prog_unknown": "{spin} Скачиваю {h}…\n📦 {done}",
 "uploading": "{spin} Отправляю…",
 "not_admin": "⛔ Это может делать только администратор.",
 "bc_prompt": "📣 Пришли текст или фото рекламы:",
 "bc_preview": "👀 Предпросмотр:\n{preview}\n\nОтправить {n} людям?",
 "bc_photo_preview": "📷 Фото + подпись:",
 "bc_send_btn": "✅ Отправить всем",
 "bc_cancel_btn": "❌ Отмена",
 "bc_sending": "📤 Отправляю…",
 "bc_done": "✅ Отправлено {ok} людям; {fail} не удалось.",
 "bc_cancelled": "❌ Отменено.",
 "bc_no_users": "❌ Пока нет пользователей.",
 "bc_empty": "❌ Пустое сообщение; пришли текст или фото.",
 "stats": "👥 Пользователи бота: {n}\n{ids}",
 "admin_panel_btn": "🛠 Панель админа",
 "admin_panel": "🛠 Панель админа\nОтправляй рассылку или управляй каналами отсюда.",
 "bc_btn": "📣 Отправить рассылку",
 "ch_btn": "📢 Каналы обязательной подписки",
 "stats_btn": "📊 Статистика",
 "addch_btn": "➕ Добавить канал",
 "back_btn": "🔙 Назад",
 "addch_prompt": "📢 Пришли имя канала:\nПример: @mychannel",
 "addch_goal_prompt": "🎯 Какая цель по подписчикам?\nПришли число (например, 500) — или 0, чтобы навсегда.",
 "addch_bad_username": "❌ Неверное имя — оно начинается с @, например @mychannel",
 "addch_bad_goal": "❌ Пришли правильное число (например, 500 или 0).",
 "delch_btn": "❌ Удалить {ch}",
 "donate_btn": "💝 Донат",
 "donate_text": "💝 Донат\n\nЕсли бот тебе полезен, можешь поддержать его через TRON или TON — нажми на адрес, чтобы скопировать:\n\n<b>TRON (TRX / USDT-TRC20):</b>\n<code>{tron}</code>\n\n<b>TON:</b>\n<code>{ton}</code>",
 "rk_download": "📥 Скачать видео",
 "download_prompt": "📥 Пришли ссылку на видео PornHub — покажу качества с размерами.",
},
"zh": {
 "start": "👋 把 PornHub 视频链接发给我，我会列出清晰度和大小，你选一个我就下载发给你。\n\n📦 发送上限：{cap}\n⚠️ 部分视频（需要登录/年龄验证）可能无法下载。",
 "need_link": "🔗 请发送有效的 PornHub 链接。",
 "only_pornhub": "❌ 仅支持 pornhub.com 的链接。",
 "private": "⛔ 这是私人机器人。",
 "checking": "🔍 正在检查视频…",
 "info_fail": "❌ 无法获取视频信息。请检查链接；部分视频需要登录或年龄验证。",
 "choose": "🎬 {title}\n⏱ {mins}:{secs:02d}\n\n请选择清晰度：",
 "too_big": "⚠️ 超出发送上限：{big}",
 "merged_only": "只有一个合并选项 — 请选择清晰度：",
 "downloading": "⏳ 正在下载 {h}…\n🎬 {title}",
 "fallback": "ℹ️ {want}p 目前不可用，改为下载 {got}…\n🎬 {title}",
 "sending": "📤 正在发送…",
 "download_fail": "❌ 下载失败 — 请检查链接；部分视频需要登录或年龄验证。",
 "too_big_file": "❌ 文件超出发送上限。",
 "send_fail": "❌ 发送到 Telegram 失败（可能是文件太大）。",
 "expired": "⏰ 此选择已过期，请重新发送链接。",
 "error": "❌ 出错了，请再试一次。",
 "join": "使用机器人前，请先加入以下频道 👇",
 "join_btn": "📢 加入 {ch}",
 "checkjoin_btn": "✅ 我已加入",
 "not_joined": "❌ 你还没有加入。",
 "joined_ok": "✅ 已确认加入！现在发送链接吧。",
 "ch_added": "✅ 已添加频道 {ch} — 目标：{target} 人（现在：{count} 人）。",
 "ch_added_perm": "✅ 已添加频道 {ch}（无目标 — 永久）。",
 "ch_exists": "⚠️ 频道 {ch} 已在列表中。",
 "ch_not_admin": "❌ 机器人不是 {ch} 的管理员 — 请先将其设为管理员。",
 "ch_not_found": "❌ 找不到频道 {ch} — 请检查用户名。",
 "ch_removed": "✅ 已移除频道 {ch}。",
 "ch_not_in_list": "❌ 频道 {ch} 不在列表中。",
 "ch_usage": "📝 用法：\n/addchannel @username [目标]\n示例：/addchannel @mychannel 500\n（无目标 = 永久）",
 "ch_list": "📢 强制加入的频道：\n{lines}\n\n移除：/delchannel @username",
 "ch_line_goal": "• {ch} — {count}/{target} 人",
 "ch_line_perm": "• {ch} — 永久（{count} 人）",
 "ch_goal_reached": "🎉 频道 {ch} 已达到 {target} 人的目标，已从强制加入中移除。",
 "ch_already_over": "⚠️ 频道 {ch} 已有 {count} 人 — 超过 {target} 人的目标；未添加。",
 "lang_pick": "🌐 请选择语言：",
 "lang_set": "✅ 语言已设置。",
 "lang_btn": "🌐 语言",
 "no_combined": "❌ 没有找到该视频的可用清晰度。",
 "merged_label": "⬇️ 720p（合并）— 大小未知",
 "unknown_size": "大小未知",
 "downloading_prog": "{spin} 正在下载 {h}…\n{bar} {pct}%\n📦 {done} / {total}",
 "downloading_prog_unknown": "{spin} 正在下载 {h}…\n📦 {done}",
 "uploading": "{spin} 正在发送…",
 "not_admin": "⛔ 只有管理员可以这样做。",
 "bc_prompt": "📣 请发送广告文字或图片：",
 "bc_preview": "👀 预览：\n{preview}\n\n发送给 {n} 人？",
 "bc_photo_preview": "📷 图片 + 说明：",
 "bc_send_btn": "✅ 发送给所有人",
 "bc_cancel_btn": "❌ 取消",
 "bc_sending": "📤 正在发送…",
 "bc_done": "✅ 已发送给 {ok} 人；{fail} 人失败。",
 "bc_cancelled": "❌ 已取消。",
 "bc_no_users": "❌ 还没有用户。",
 "bc_empty": "❌ 内容为空；请发送文字或图片。",
 "stats": "👥 机器人用户：{n}\n{ids}",
 "admin_panel_btn": "🛠 管理面板",
 "admin_panel": "🛠 管理面板\n在这里发送群发消息或管理强制加入频道。",
 "bc_btn": "📣 发送群发消息",
 "ch_btn": "📢 强制加入频道",
 "stats_btn": "📊 用户统计",
 "addch_btn": "➕ 添加频道",
 "back_btn": "🔙 返回",
 "addch_prompt": "📢 请发送频道用户名：\n示例：@mychannel",
 "addch_goal_prompt": "🎯 目标是多少人？\n请发送数字（例如 500）— 或 0 表示永久。",
 "addch_bad_username": "❌ 用户名不对 — 以 @ 开头，例如 @mychannel",
 "addch_bad_goal": "❌ 请发送有效数字（例如 500 或 0）。",
 "delch_btn": "❌ 移除 {ch}",
 "donate_btn": "💝 打赏",
 "donate_text": "💝 打赏\n\n如果这个机器人对你有用，可以用 TRON 或 TON 支持它 — 点击地址即可复制：\n\n<b>TRON（TRX / USDT-TRC20）：</b>\n<code>{tron}</code>\n\n<b>TON：</b>\n<code>{ton}</code>",
 "rk_download": "📥 下载视频",
 "download_prompt": "📥 把 PornHub 视频链接发给我，我会列出清晰度和大小。",
},
}


def load_max_bytes():
    try:
        with open(MAX_MB_PATH) as f:
            return int(f.read().strip()) * 1024 * 1024
    except (OSError, ValueError):
        return DEFAULT_MAX_MB * 1024 * 1024


MAX_BYTES = load_max_bytes()


def load_api_base():
    try:
        with open(API_BASE_PATH) as f:
            base = f.read().strip().rstrip("/")
            if base:
                return base
    except OSError:
        pass
    return "https://api.telegram.org"

URL_RE = re.compile(r"https?://[^\s]+", re.IGNORECASE)


def load_token():
    with open(TOKEN_PATH) as f:
        return f.read().strip()


TOKEN = load_token()
API = f"{load_api_base()}/bot{TOKEN}"


def load_allowed():
    try:
        with open(ALLOWED_PATH) as f:
            return {int(x.strip()) for x in f if x.strip().isdigit()}
    except OSError:
        return set()


ALLOWED = load_allowed()


def load_user_langs():
    try:
        with open(LANG_PATH) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


USER_LANGS = load_user_langs()


def _load_json(path):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _save_json(path, data):
    try:
        tmp = path + ".tmp"
        with open(tmp, "w") as f:
            json.dump(data, f)
        os.replace(tmp, path)
    except OSError as e:
        print(f"save {path} failed: {e}", flush=True)


# Forced-join channels: {"@channel": {"target": int, "added": ts}}
# target 0 = permanent (never auto-removed); target N = auto-remove
# once the channel reaches N members. Admin manages it with
# /addchannel, /delchannel and /channels.
CHANNELS = _load_json(CHANNELS_PATH)
if not CHANNELS:
    CHANNELS = {REQUIRED_CHANNEL: {"target": 0, "added": time.time()}}
    _save_json(CHANNELS_PATH, CHANNELS)


def save_channels():
    _save_json(CHANNELS_PATH, CHANNELS)


# Registered users (passed the join gate): {str(chat_id): {"lang": .., "first_seen": ts}}
USERS = _load_json(USERS_PATH)
# Seed from language picks so users known before users.json existed are included.
for _uid, _lang in list(USER_LANGS.items()):
    if _uid not in USERS:
        USERS[_uid] = {"lang": _lang, "first_seen": time.time()}
if USERS:
    _save_json(USERS_PATH, USERS)


def register_user(user_id, lang):
    uid = str(user_id)
    if uid not in USERS:
        USERS[uid] = {"lang": lang, "first_seen": time.time()}
        _save_json(USERS_PATH, USERS)
    elif USERS[uid].get("lang") != lang:
        USERS[uid]["lang"] = lang
        _save_json(USERS_PATH, USERS)


# Admin broadcast draft (in memory only): {admin_id: {"photo": file_id|None, "caption": str, "text": str}}
BROADCAST_DRAFT = {}
# Admins waiting to send the broadcast content:
# {admin_id: (chat_id, panel_message_id) or None} — the panel message
# is edited into the preview; None (typed /broadcast) sends fresh.
BROADCAST_WAIT = {}


def save_user_langs():
    try:
        tmp = LANG_PATH + ".tmp"
        with open(tmp, "w") as f:
            json.dump(USER_LANGS, f)
        os.replace(tmp, LANG_PATH)
    except OSError as e:
        print(f"save_user_langs failed: {e}", flush=True)


def normalize_lang(code):
    if not code:
        return None
    code = code.lower().replace("_", "-")
    if code.startswith("zh"):
        return "zh"
    if code in LANGS:
        return code
    return None


def get_lang(user_id, tg_code=None):
    saved = USER_LANGS.get(str(user_id))
    if saved in LANGS:
        return saved
    return normalize_lang(tg_code) or "fa"


def t(key, lang, **kw):
    s = STRINGS.get(lang, STRINGS["fa"]).get(key, STRINGS["fa"][key])
    return s.format(**kw) if kw else s


# token -> {url, fmt, height, title, chat_id, status_id, ts, size}
# Persisted to pending.json so quality buttons keep working across
# bot restarts (an in-memory dict made every button die on restart).
PENDING = {}
PENDING_TTL = 86400  # 24h


def load_pending():
    try:
        with open(PENDING_PATH) as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {}
    now = time.time()
    return {k: v for k, v in data.items()
            if isinstance(v, dict) and now - v.get("ts", 0) <= PENDING_TTL}


def save_pending():
    try:
        tmp = PENDING_PATH + ".tmp"
        with open(tmp, "w") as f:
            json.dump(PENDING, f)
        os.replace(tmp, PENDING_PATH)
    except OSError as e:
        print(f"save_pending failed: {e}", flush=True)


PENDING.update(load_pending())


class ApiError(Exception):
    """Telegram Bot API error with its description (e.g. for
    'message is not modified' handling)."""

    def __init__(self, description, error_code=None):
        super().__init__(description)
        self.description = description or ""
        self.error_code = error_code


def _has_style(obj):
    if isinstance(obj, dict):
        return "style" in obj or any(_has_style(v) for v in obj.values())
    if isinstance(obj, list):
        return any(_has_style(v) for v in obj)
    return False


def _strip_style(obj):
    if isinstance(obj, dict):
        return {k: _strip_style(v) for k, v in obj.items() if k != "style"}
    if isinstance(obj, list):
        return [_strip_style(v) for v in obj]
    return obj


def api_json(method, params=None, timeout=60, _style_retry=True):
    """Call the Bot API; raise ApiError on a Telegram error reply.

    Coloured buttons (`style`, Bot API 9.4+) are stripped and the
    call retried once if the server rejects the request with a 400,
    so an old Bot API server degrades to plain buttons instead of
    breaking the message.
    """
    data = json.dumps(params or {}).encode()
    req = urllib.request.Request(
        f"{API}/{method}", data=data,
        headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = json.load(r)
    except urllib.error.HTTPError as e:
        try:
            body = json.load(e)
        except Exception:
            body = {}
        desc = body.get("description") or f"HTTP {e.code}"
        if _style_retry and e.code == 400 and _has_style(params):
            print(f"{method} rejected ({desc}); retrying without "
                  f"button style", flush=True)
            return api_json(method, _strip_style(params), timeout,
                            _style_retry=False)
        raise ApiError(desc, body.get("error_code") or e.code)
    if isinstance(body, dict) and body.get("ok") is False:
        desc = body.get("description") or "Bot API error"
        if _style_retry and body.get("error_code") == 400 \
                and _has_style(params):
            print(f"{method} rejected ({desc}); retrying without "
                  f"button style", flush=True)
            return api_json(method, _strip_style(params), timeout,
                            _style_retry=False)
        raise ApiError(desc, body.get("error_code"))
    return body


def send_message(chat_id, text, reply_to=None, reply_markup=None,
                 parse_mode=None):
    params = {"chat_id": chat_id, "text": text}
    if reply_to:
        params["reply_to_message_id"] = reply_to
    if reply_markup:
        params["reply_markup"] = reply_markup
    if parse_mode:
        params["parse_mode"] = parse_mode
    try:
        return api_json("sendMessage", params)
    except Exception as e:
        print(f"sendMessage failed: {e}", flush=True)
        return None


def send_photo(chat_id, photo, caption=None, reply_markup=None):
    params = {"chat_id": chat_id, "photo": photo}
    if caption:
        params["caption"] = caption
    if reply_markup:
        params["reply_markup"] = reply_markup
    try:
        return api_json("sendPhoto", params)
    except Exception as e:
        print(f"sendPhoto failed: {e}", flush=True)
        return None


# Explicit empty keyboard: clears the inline buttons on edit (omitting
# reply_markup is not relied on to remove them).
CLEAR_KB = {"inline_keyboard": []}


def edit_message(chat_id, message_id, text, reply_markup=None,
                 parse_mode=None, allow_caption=False):
    """Edit a message in place. Returns True when the message now
    shows `text` (including 'message is not modified'), False when it
    cannot be edited (deleted / too old / not ours). Never raises.

    allow_caption: fall back to editMessageCaption for photo messages
    (the broadcast preview), which have no text to edit.
    """
    if not message_id:
        return False
    params = {"chat_id": chat_id, "message_id": message_id, "text": text}
    if reply_markup:
        params["reply_markup"] = reply_markup
    if parse_mode:
        params["parse_mode"] = parse_mode
    try:
        api_json("editMessageText", params)
        return True
    except ApiError as e:
        if "message is not modified" in e.description:
            return True
        if allow_caption:
            cap = {"chat_id": chat_id, "message_id": message_id,
                   "caption": text[:1024]}
            if reply_markup:
                cap["reply_markup"] = reply_markup
            if parse_mode:
                cap["parse_mode"] = parse_mode
            try:
                api_json("editMessageCaption", cap)
                return True
            except ApiError as e2:
                if "message is not modified" in e2.description:
                    return True
                print(f"editMessageCaption failed: {e2}", flush=True)
            except Exception as e2:
                print(f"editMessageCaption failed: {e2}", flush=True)
        print(f"editMessageText failed: {e}", flush=True)
        return False
    except Exception as e:
        print(f"editMessageText failed: {e}", flush=True)
        return False


def edit_or_send(chat_id, message_id, text, reply_markup=None,
                 parse_mode=None, allow_caption=False):
    """Callback navigation: edit the existing message; only when it
    cannot be edited (deleted/too old) send a fresh one instead.
    Returns the message_id that now carries `text` (or None)."""
    if message_id and edit_message(
            chat_id, message_id, text, reply_markup=reply_markup,
            parse_mode=parse_mode,
            allow_caption=allow_caption) is not False:
        return message_id
    sent = send_message(chat_id, text, reply_markup=reply_markup,
                        parse_mode=parse_mode)
    if sent and sent.get("result"):
        return sent["result"].get("message_id")
    return None


def delete_message(chat_id, message_id):
    """Best-effort delete; failure (too old, already gone) is fine."""
    if not message_id:
        return False
    try:
        api_json("deleteMessage",
                 {"chat_id": chat_id, "message_id": message_id})
        return True
    except Exception as e:
        print(f"deleteMessage failed (ignored): {e}", flush=True)
        return False


def answer_callback(callback_query_id, text=None):
    params = {"callback_query_id": callback_query_id}
    if text:
        params["text"] = text
    try:
        api_json("answerCallbackQuery", params)
    except Exception as e:
        print(f"answerCallbackQuery failed: {e}", flush=True)


def get_chat_member_count(channel):
    """Member count of a channel, or None if the bot cannot read it
    (e.g. it is not an admin there)."""
    try:
        r = api_json("getChatMemberCount", {"chat_id": channel}, timeout=15)
        count = r.get("result")
        return count if isinstance(count, int) else None
    except Exception as e:
        print(f"getChatMemberCount {channel} failed: {e}", flush=True)
        return None


def check_channel_goals():
    """Drop promo channels that reached their member goal (target > 0)
    and notify the admin. Only counts channels with a goal, so the
    permanent channel costs no extra API call."""
    removed = []
    for ch, info in list(CHANNELS.items()):
        target = info.get("target") or 0
        if target <= 0:
            continue
        count = get_chat_member_count(ch)
        if count is not None and count >= target:
            del CHANNELS[ch]
            removed.append((ch, target, count))
    if removed:
        save_channels()
        for ch, target, count in removed:
            print(f"channel goal reached: {ch} {count}>={target}, removed",
                  flush=True)
            for admin_id in ADMIN_IDS:
                send_message(admin_id, t(
                    "ch_goal_reached", get_lang(admin_id),
                    ch=ch, target=target))


def is_member(user_id):
    """True if the user is in every forced-join channel (or there are none).

    On API errors (e.g. bot is not an admin of a channel) fail open
    and log, so users are never stuck by a misconfigured channel.
    """
    check_channel_goals()
    for ch in list(CHANNELS):
        try:
            r = api_json("getChatMember", {
                "chat_id": ch, "user_id": user_id}, timeout=15)
            if r.get("result", {}).get("status") not in (
                    "member", "administrator", "creator", "restricted"):
                return False
        except Exception as e:
            print(f"join check failed: {e}", flush=True)
    return True


def join_keyboard(lang):
    rows = [[{"text": t("join_btn", lang, ch=ch), "style": "primary",
              "url": f"https://t.me/{ch.lstrip('@')}"}]
            for ch in CHANNELS]
    rows.append([{"text": t("checkjoin_btn", lang), "style": "success",
                  "callback_data": "checkjoin"}])
    return {"inline_keyboard": rows}


def ensure_joined(chat_id, user_id, lang):
    if is_member(user_id):
        return True
    send_message(chat_id, t("join", lang), reply_markup=join_keyboard(lang))
    return False


def probe_video(path):
    """Return (width, height, duration_seconds) via ffprobe, or None."""
    if not shutil.which("ffprobe"):
        return None
    try:
        p = subprocess.run(
            ["ffprobe", "-v", "error", "-select_streams", "v:0",
             "-show_entries", "stream=width,height,duration",
             "-of", "json", path],
            capture_output=True, text=True, timeout=120)
        if p.returncode != 0:
            return None
        s = (json.loads(p.stdout).get("streams") or [{}])[0]
        w, h = int(s.get("width") or 0), int(s.get("height") or 0)
        d = float(s.get("duration") or 0)
        if w and h and d:
            return w, h, int(d)
    except Exception as e:
        print(f"probe_video failed: {e}", flush=True)
    return None


def make_thumb(path, duration):
    """Extract a JPEG thumbnail (<=320px, <200KB) via ffmpeg, or None."""
    if not shutil.which("ffmpeg"):
        return None
    out = os.path.join(TMPDIR, "thumb.jpg")
    ss = max(1, min(10, int(duration / 4) if duration else 2))
    for width, q in ((320, 6), (320, 12), (160, 8)):
        try:
            p = subprocess.run(
                ["ffmpeg", "-y", "-v", "error", "-ss", str(ss), "-i", path,
                 "-vframes", "1", "-vf", f"scale={width}:-1",
                 "-q:v", str(q), out],
                capture_output=True, text=True, timeout=120)
            if p.returncode == 0 and os.path.exists(out) \
                    and 0 < os.path.getsize(out) < 200 * 1024:
                return out
        except Exception as e:
            print(f"make_thumb failed: {e}", flush=True)
    return None


def send_video(chat_id, path, caption):
    # Explicit attributes: the local Bot API server does not compute them
    # (it sends duration 0, 320x320, no thumb), which makes videos show
    # up black with 0:00 and no thumbnail.
    probed = probe_video(path)
    thumb = make_thumb(path, probed[2]) if probed else None
    boundary = "----phdlboundary"
    body = b""
    fields = {"chat_id": str(chat_id), "caption": caption,
              "supports_streaming": "true"}
    if probed:
        fields["width"] = str(probed[0])
        fields["height"] = str(probed[1])
        fields["duration"] = str(probed[2])
    for name, value in fields.items():
        body += (f"--{boundary}\r\nContent-Disposition: form-data; "
                 f"name=\"{name}\"\r\n\r\n{value}\r\n").encode()
    with open(path, "rb") as f:
        data = f.read()
    body += (f"--{boundary}\r\nContent-Disposition: form-data; "
             f"name=\"video\"; filename=\"video.mp4\"\r\n"
             f"Content-Type: video/mp4\r\n\r\n").encode() + data + b"\r\n"
    if thumb:
        with open(thumb, "rb") as f:
            tdata = f.read()
        body += (f"--{boundary}\r\nContent-Disposition: form-data; "
                 f"name=\"thumb\"; filename=\"thumb.jpg\"\r\n"
                 f"Content-Type: image/jpeg\r\n\r\n").encode() + tdata + b"\r\n"
    body += f"--{boundary}--\r\n".encode()
    req = urllib.request.Request(f"{API}/sendVideo", data=body)
    req.add_header("Content-Type", f"multipart/form-data; boundary={boundary}")
    with urllib.request.urlopen(req, timeout=UPLOAD_TIMEOUT) as r:
        return json.load(r)


def get_updates(offset, timeout=30):
    try:
        return api_json("getUpdates", {
            "offset": offset, "timeout": timeout}, timeout=timeout + 10)
    except Exception as e:
        print(f"getUpdates failed: {e}", flush=True)
        time.sleep(3)
        return {"ok": False, "result": []}


def is_pornhub_url(url):
    try:
        host = urllib.parse.urlparse(url).netloc.lower()
    except Exception:
        return False
    return host == "pornhub.com" or host.endswith(".pornhub.com")


def refresh_cookies():
    """PornHub 410s yt-dlp without session cookies; fetch a fresh jar."""
    try:
        subprocess.run(
            ["curl", "-s", "--max-time", "25", "-A", UA,
             "-c", COOKIES_PATH, "https://www.pornhub.com/video"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=40)
        return os.path.exists(COOKIES_PATH)
    except Exception as e:
        print(f"refresh_cookies failed: {e}", flush=True)
        return False


def ytdlp_base_args():
    args = ["yt-dlp", "--no-playlist", "--no-warnings",
            "--impersonate", "chrome"]
    if os.path.exists(COOKIES_PATH):
        args += ["--cookies", COOKIES_PATH]
    return args


def extract_info(url):
    """Return yt-dlp -J metadata dict, or None on failure."""
    refresh_cookies()
    cmd = ytdlp_base_args() + ["-J", url]
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    except subprocess.TimeoutExpired:
        return None
    if p.returncode != 0:
        print(f"yt-dlp -J failed rc={p.returncode}: {p.stderr[-300:]}",
              flush=True)
        return None
    try:
        return json.loads(p.stdout)
    except json.JSONDecodeError:
        return None


def combined_formats(info):
    fmts = info.get("formats") or []
    out = [f for f in fmts
           if f.get("vcodec") not in (None, "none")
           and f.get("acodec") not in (None, "none")
           and f.get("ext") == "mp4"]
    out.sort(key=lambda f: f.get("height") or 0, reverse=True)
    return out


def fmt_size(f, duration=0):
    size = f.get("filesize") or f.get("filesize_approx")
    if size:
        return size
    tbr = f.get("tbr")  # kbps; estimate bytes from bitrate x duration
    if tbr and duration:
        return int(tbr * 1000 / 8 * duration)
    return 0


def human_size(n, lang="fa"):
    if not n:
        return STRINGS.get(lang, STRINGS["fa"])["unknown_size"]
    if n >= 1024 ** 3:
        return f"~{n / 1024 ** 3:.1f} GB"
    if n >= 1024 ** 2:
        return f"~{int(round(n / 1024 ** 2))} MB"
    return f"~{max(1, int(round(n / 1024)))} KB"


def quality_options(info):
    """Dedupe combined mp4 formats by height (keep biggest per height).

    Returns (options, too_big): options is a list of
    {height, format_id, size} sorted high -> low; too_big the same
    shape for qualities whose size exceeds the upload cap.
    """
    duration = info.get("duration") or 0
    by_height = {}
    for f in combined_formats(info):
        h = f.get("height") or 0
        size = fmt_size(f, duration)
        cur = by_height.get(h)
        if cur is None or size > cur["size"]:
            by_height[h] = {"height": h, "format_id": f["format_id"],
                            "size": size}
    options, too_big = [], []
    for h in sorted(by_height, reverse=True):
        opt = by_height[h]
        if opt["size"] and opt["size"] > MAX_BYTES:
            too_big.append(opt)
        else:
            options.append(opt)
    return options, too_big


def prune_pending():
    now = time.time()
    changed = False
    for token in [t for t, p in PENDING.items()
                  if now - p["ts"] > PENDING_TTL]:
        del PENDING[token]
        changed = True
    if changed:
        save_pending()


def fmt_mb(n):
    return f"{n / 1024 / 1024:.1f} MB"


SPINNER = ["⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏"]


def progress_bar(pct, width=10):
    filled = max(0, min(width, int(pct / 100 * width)))
    return "█" * filled + "░" * (width - filled)


def download(url, fmt, outpath, total=0, on_progress=None):
    """Download with yt-dlp; call on_progress(done, total) every ~3s.

    The progress callback is display-only: any error inside it is
    swallowed so the animation can never break the download.

    stdout/stderr go to DEVNULL on purpose: with PIPEs nobody drains
    them, the 64 KB pipe fills up and yt-dlp blocks on writing its
    progress lines, which throttles long downloads to a crawl.
    A stall watchdog kills the download if the file stops growing
    for 180 s, and an overall 3600 s cap stops endless downloads.
    """
    cmd = ytdlp_base_args() + [
        "-f", fmt, "-o", outpath,
        "--socket-timeout", "30", "--retries", "3", url]
    try:
        p = subprocess.Popen(cmd, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL)
    except Exception as e:
        print(f"yt-dlp start failed: {e}", flush=True)
        return False
    part = outpath + ".part"
    start = time.time()
    last_edit = 0.0
    last_size = 0
    last_growth = start
    while p.poll() is None:
        time.sleep(1)
        now = time.time()
        done = 0
        for cand in (part, outpath):
            if os.path.exists(cand):
                done = max(done, os.path.getsize(cand))
        if done > last_size:
            last_size = done
            last_growth = now
        if now - last_growth > 180:
            print("yt-dlp stalled (no growth for 180s), killing",
                  flush=True)
            p.kill()
            break
        if now - start > 3600:
            print("yt-dlp timed out after 3600s, killing", flush=True)
            p.kill()
            break
        if on_progress and now - last_edit >= 3:
            last_edit = now
            try:
                on_progress(done, total)
            except Exception as e:
                print(f"progress callback failed: {e}", flush=True)
    p.wait()
    if p.returncode != 0:
        print(f"yt-dlp download failed rc={p.returncode}", flush=True)
        return False
    return os.path.exists(outpath) and os.path.getsize(outpath) > 0


def send_video_animated(chat_id, status_id, path, caption, lang):
    """Send the video while the status message spins; returns sendVideo.

    The upload runs in a thread; the main thread edits the status
    message with a rotating spinner every ~3s until it finishes.
    """
    result = {}

    def _send():
        try:
            result["res"] = send_video(chat_id, path, caption)
        except Exception as e:
            result["err"] = e

    th = threading.Thread(target=_send, daemon=True)
    th.start()
    i = 0
    while th.is_alive():
        th.join(timeout=3)
        if th.is_alive() and status_id:
            edit_message(chat_id, status_id,
                         t("uploading", lang,
                           spin=SPINNER[i % len(SPINNER)]),
                         reply_markup=CLEAR_KB)
            i += 1
    if "err" in result:
        raise result["err"]
    return result.get("res")


def resolve_format(url, height, fallback_fmt):
    """Re-extract fresh info and find the best combined mp4 at `height`.

    PornHub's format list is unstable across extractions (the same video
    can expose different hls-* ids minutes apart), so a format_id picked
    from an earlier -J run may be "not available" at download time.
    Resolve by height instead. Tries up to 3 fresh extractions; if the
    exact height never shows up, returns the highest available height
    below it. Returns (format_id, height) or (fallback_fmt, height).
    """
    best_lower = (None, 0)
    for _ in range(3):
        info = extract_info(url)
        if not info:
            continue
        duration = info.get("duration") or 0
        for f in combined_formats(info):
            h = f.get("height") or 0
            if h == height:
                return f["format_id"], h
            if 0 < h < height and h > best_lower[1]:
                best_lower = (f["format_id"], h)
        if best_lower[0]:
            # Exact height missing but a lower one exists; one more
            # extraction may still surface the exact height.
            continue
    if best_lower[0]:
        return best_lower
    return fallback_fmt, height


def send_downloaded(chat_id, status_id, url, fmt, title, height_label,
                    lang, total_size=0):
    """Download fmt and send it; update the status message. Returns bool."""
    os.makedirs(TMPDIR, exist_ok=True)
    outpath = os.path.join(TMPDIR, "video.mp4")
    if os.path.exists(outpath):
        os.remove(outpath)
    try:
        height = int(height_label.rstrip("p"))
    except ValueError:
        height = 0
    status_text = None
    if height:
        fmt, got_height = resolve_format(url, height, fmt)
        if got_height != height:
            height_label = f"{got_height}p"
            status_text = t("fallback", lang, want=height,
                            got=height_label, title=title)
    if status_text is None:
        status_text = t("downloading", lang, h=height_label, title=title)
    # Quality buttons -> progress, same message. If that message is
    # gone, a fresh status message takes over for the whole download.
    status_id = edit_or_send(chat_id, status_id, status_text,
                             reply_markup=CLEAR_KB)

    def _prog(done, total):
        spin = SPINNER[int(time.time()) % len(SPINNER)]
        if total:
            pct = min(100, int(done * 100 / total))
            text = t("downloading_prog", lang, spin=spin, h=height_label,
                     bar=progress_bar(pct), pct=pct,
                     done=fmt_mb(done), total=human_size(total, lang))
        else:
            text = t("downloading_prog_unknown", lang, spin=spin,
                     h=height_label, done=fmt_mb(done))
        if status_id:
            # Plain edit (no send fallback): a deleted status message
            # must not spawn a new message every progress tick.
            edit_message(chat_id, status_id, text, reply_markup=CLEAR_KB)

    if not download(url, fmt, outpath, total_size, _prog):
        edit_or_send(chat_id, status_id, t("download_fail", lang),
                     reply_markup=CLEAR_KB)
        return False
    if os.path.getsize(outpath) > MAX_BYTES + 1024 * 1024:
        try:
            os.remove(outpath)
        except OSError:
            pass
        edit_or_send(chat_id, status_id, t("too_big_file", lang),
                     reply_markup=CLEAR_KB)
        return False
    if status_id:
        edit_message(chat_id, status_id, t("sending", lang),
                     reply_markup=CLEAR_KB)
    try:
        send_video_animated(chat_id, status_id, outpath,
                            f"🎬 {title} ({height_label})", lang)
    except Exception as e:
        print(f"sendVideo failed: {e}", flush=True)
        edit_or_send(chat_id, status_id, t("send_fail", lang),
                     reply_markup=CLEAR_KB)
        return False
    finally:
        try:
            os.remove(outpath)
        except OSError:
            pass
    delete_message(chat_id, status_id)
    return True


def lang_keyboard():
    rows = [[{"text": LANGS[c], "callback_data": f"lang:{c}"}]
            for c in ("fa", "en", "ru", "zh")]
    return {"inline_keyboard": rows}


def start_keyboard(lang, is_admin=False):
    rows = [[{"text": t("lang_btn", lang), "callback_data": "lang:pick"}],
            [{"text": t("donate_btn", lang), "callback_data": "donate"}]]
    if is_admin:
        rows.append([{"text": t("admin_panel_btn", lang),
                      "style": "primary",
                      "callback_data": "admin:panel"}])
    return {"inline_keyboard": rows}


# Persistent bottom reply keyboard: ONE big full-width button
# (Mori's choice, 12 Dec 2026). This bot has no panel/mini-app, so
# the button is the main action — «📥 دانلود ویدیو» — and pressing
# it prompts for a video link (through the forced-join gate). Sent
# on /start and refreshed on language change; later messages never
# remove it.
def reply_keyboard(lang):
    return {"keyboard": [[{"text": t("rk_download", lang),
                           "style": "primary"}]],
            "resize_keyboard": True, "is_persistent": True}


def is_download_label(text):
    """True if text is the bottom-button label in any of the 4
    languages (a stale keyboard after a language switch still works)."""
    text = (text or "").strip()
    return any(text == STRINGS[lang]["rk_download"] for lang in LANGS)


def donate_keyboard(lang):
    return {"inline_keyboard": [[
        {"text": t("back_btn", lang), "callback_data": "home"}]]}


def donate_text(lang):
    return t("donate_text", lang, tron=DONATE_TRON, ton=DONATE_TON)


def admin_panel_keyboard(lang):
    return {"inline_keyboard": [
        [{"text": t("bc_btn", lang), "style": "primary",
          "callback_data": "admin:broadcast"}],
        [{"text": t("ch_btn", lang), "callback_data": "admin:channels"}],
        [{"text": t("stats_btn", lang), "callback_data": "admin:stats"}]]}


def channels_view(lang):
    """(text, keyboard) for the admin channels screen."""
    check_channel_goals()
    lines = []
    for ch, info in CHANNELS.items():
        count = get_chat_member_count(ch)
        count_s = str(count) if count is not None else "؟"
        target = info.get("target") or 0
        if target > 0:
            lines.append(t("ch_line_goal", lang, ch=ch,
                           count=count_s, target=target))
        else:
            lines.append(t("ch_line_perm", lang, ch=ch, count=count_s))
    text = t("ch_list", lang, lines="\n".join(lines) or "—")
    rows = [[{"text": t("addch_btn", lang), "style": "primary",
              "callback_data": "admin:addchannel"}]]
    for ch in CHANNELS:
        rows.append([{"text": t("delch_btn", lang, ch=ch),
                      "style": "danger",
                      "callback_data": f"admin:del:{ch}"}])
    rows.append([{"text": t("back_btn", lang), "callback_data": "admin:panel"}])
    return text, {"inline_keyboard": rows}


def add_channel(user_id, lang, ch, target):
    """Shared add logic for /addchannel and the button flow.
    Returns the reply text (already in the admin's language)."""
    if ch in CHANNELS:
        return t("ch_exists", lang, ch=ch)
    count = get_chat_member_count(ch)
    if count is None:
        try:
            api_json("getChat", {"chat_id": ch}, timeout=15)
        except Exception:
            return t("ch_not_found", lang, ch=ch)
        return t("ch_not_admin", lang, ch=ch)
    if target > 0 and count >= target:
        return t("ch_already_over", lang, ch=ch, count=count, target=target)
    CHANNELS[ch] = {"target": target, "added": time.time()}
    save_channels()
    if target > 0:
        return t("ch_added", lang, ch=ch, target=target, count=count)
    return t("ch_added_perm", lang, ch=ch)


# Admin add-channel flow state (in memory only):
# {admin_id: {"step": "wait_channel"|"wait_goal", "ch": str}}
ADDCH_STATE = {}


def broadcast_keyboard(lang):
    return {"inline_keyboard": [
        [{"text": t("bc_send_btn", lang), "style": "success",
          "callback_data": "bc:send"}],
        [{"text": t("bc_cancel_btn", lang), "style": "danger",
          "callback_data": "bc:cancel"}]]}


def do_broadcast(admin_id, lang):
    """Send the stored draft to every registered user except the admin.

    Returns (ok, fail). Users who blocked the bot (403) are dropped
    from the registry.
    """
    draft = BROADCAST_DRAFT.pop(admin_id, None)
    if not draft:
        return 0, 0
    ok = fail = 0
    dropped = []
    for uid in list(USERS):
        if int(uid) == admin_id:
            continue
        try:
            if draft.get("photo"):
                r = send_photo(int(uid), draft["photo"],
                               caption=draft.get("caption") or None)
            else:
                r = send_message(int(uid), draft["text"])
            if r and r.get("ok"):
                ok += 1
            else:
                fail += 1
        except Exception as e:
            fail += 1
            if "403" in str(e):
                dropped.append(uid)
        time.sleep(0.1)
    for uid in dropped:
        USERS.pop(uid, None)
    if dropped:
        _save_json(USERS_PATH, USERS)
    return ok, fail


def handle_message(msg):
    chat_id = msg["chat"]["id"]
    user_id = msg["from"]["id"]
    lang = get_lang(user_id, msg["from"].get("language_code"))
    text = msg.get("text") or ""
    if ALLOWED and user_id not in ALLOWED:
        send_message(chat_id, t("private", lang))
        return
    if is_download_label(text):
        # Bottom-button press: remove the user's button text so the
        # chat stays clean (best-effort), then prompt for a link —
        # but the forced-join gate comes first. Checked before the
        # admin broadcast / add-channel states so a press is never
        # captured as content.
        delete_message(chat_id, msg.get("message_id"))
        if not ensure_joined(chat_id, user_id, lang):
            return
        register_user(user_id, lang)
        send_message(chat_id, t("download_prompt", lang),
                     reply_markup=reply_keyboard(lang))
        return
    if text.startswith("/donate"):
        if not ensure_joined(chat_id, user_id, lang):
            return
        register_user(user_id, lang)
        send_message(chat_id, donate_text(lang), parse_mode="HTML")
        return
    if text.startswith("/broadcast"):
        if user_id not in ADMIN_IDS:
            send_message(chat_id, t("not_admin", lang))
            return
        BROADCAST_WAIT[user_id] = None
        send_message(chat_id, t("bc_prompt", lang))
        return
    if text.startswith("/stats"):
        if user_id not in ADMIN_IDS:
            send_message(chat_id, t("not_admin", lang))
            return
        ids = ", ".join(sorted(USERS, key=int)) or "—"
        send_message(chat_id, t("stats", lang, n=len(USERS), ids=ids))
        return
    if text.startswith("/addchannel"):
        if user_id not in ADMIN_IDS:
            send_message(chat_id, t("not_admin", lang))
            return
        parts = text.split()
        if len(parts) < 2 or not parts[1].startswith("@"):
            send_message(chat_id, t("ch_usage", lang))
            return
        ch = "@" + parts[1][1:].lower()
        target = 0
        if len(parts) >= 3:
            try:
                target = int(parts[2])
                if target < 0:
                    raise ValueError
            except ValueError:
                send_message(chat_id, t("ch_usage", lang))
                return
        send_message(chat_id, add_channel(user_id, lang, ch, target))
        return
    if text.startswith("/delchannel"):
        if user_id not in ADMIN_IDS:
            send_message(chat_id, t("not_admin", lang))
            return
        parts = text.split()
        if len(parts) < 2 or not parts[1].startswith("@"):
            send_message(chat_id, t("ch_usage", lang))
            return
        ch = "@" + parts[1][1:].lower()
        if ch not in CHANNELS:
            send_message(chat_id, t("ch_not_in_list", lang, ch=ch))
            return
        del CHANNELS[ch]
        save_channels()
        send_message(chat_id, t("ch_removed", lang, ch=ch))
        return
    if text.startswith("/channels"):
        if user_id not in ADMIN_IDS:
            send_message(chat_id, t("not_admin", lang))
            return
        text_out, kb = channels_view(lang)
        send_message(chat_id, text_out, reply_markup=kb)
        return
    if user_id in ADDCH_STATE and not text.startswith("/"):
        state = ADDCH_STATE[user_id]
        panel_id = state.get("message_id")
        if state["step"] == "wait_channel":
            name = text.strip()
            if not name.startswith("@") or len(name) < 2:
                state["message_id"] = edit_or_send(
                    chat_id, panel_id,
                    t("addch_bad_username", lang) + "\n\n"
                    + t("addch_prompt", lang), reply_markup=CLEAR_KB)
                return
            state["ch"] = "@" + name[1:].lower()
            state["step"] = "wait_goal"
            state["message_id"] = edit_or_send(
                chat_id, panel_id, t("addch_goal_prompt", lang),
                reply_markup=CLEAR_KB)
            return
        if state["step"] == "wait_goal":
            try:
                target = int(text.strip())
                if target < 0:
                    raise ValueError
            except ValueError:
                state["message_id"] = edit_or_send(
                    chat_id, panel_id,
                    t("addch_bad_goal", lang) + "\n\n"
                    + t("addch_goal_prompt", lang),
                    reply_markup=CLEAR_KB)
                return
            ADDCH_STATE.pop(user_id, None)
            edit_or_send(
                chat_id, panel_id,
                add_channel(user_id, lang, state["ch"], target),
                reply_markup={"inline_keyboard": [[
                    {"text": t("ch_btn", lang),
                     "callback_data": "admin:channels"}]]})
            return
    if user_id in BROADCAST_WAIT and not text.startswith("/"):
        panel = BROADCAST_WAIT[user_id]
        panel_id = panel[1] if panel else None
        photo = msg.get("photo")
        caption = msg.get("caption") or ""
        if photo:
            file_id = photo[-1]["file_id"]
            BROADCAST_DRAFT[user_id] = {"photo": file_id,
                                        "caption": caption, "text": ""}
            preview = t("bc_photo_preview", lang)
            if caption:
                preview += f"\n{caption}"
            n = max(len(USERS) - 1, 0)
            preview_text = t("bc_preview", lang, preview=preview, n=n)
            edited = False
            if panel_id:
                try:
                    api_json("editMessageMedia", {
                        "chat_id": chat_id, "message_id": panel_id,
                        "media": {"type": "photo", "media": file_id,
                                  "caption": preview_text[:1024]},
                        "reply_markup": broadcast_keyboard(lang)})
                    edited = True
                except Exception as e:
                    print(f"editMessageMedia failed: {e}", flush=True)
            if not edited:
                send_photo(chat_id, file_id, caption=preview_text,
                           reply_markup=broadcast_keyboard(lang))
        elif text:
            BROADCAST_DRAFT[user_id] = {"photo": None, "caption": "",
                                        "text": text}
            n = max(len(USERS) - 1, 0)
            edit_or_send(chat_id, panel_id,
                         t("bc_preview", lang, preview=text, n=n),
                         reply_markup=broadcast_keyboard(lang))
        else:
            edit_or_send(chat_id, panel_id,
                         t("bc_empty", lang) + "\n\n"
                         + t("bc_prompt", lang),
                         reply_markup=CLEAR_KB)
            return
        BROADCAST_WAIT.pop(user_id, None)
        return
    if text.startswith("/start") or text.startswith("/language"):
        BROADCAST_WAIT.pop(user_id, None)
        ADDCH_STATE.pop(user_id, None)
        if not ensure_joined(chat_id, user_id, lang):
            return
        register_user(user_id, lang)
        if text.startswith("/language") or str(user_id) not in USER_LANGS:
            send_message(chat_id, t("lang_pick", lang),
                         reply_markup=lang_keyboard())
            return
        cap = human_size(MAX_BYTES, lang).replace("~", "")
        send_message(chat_id, t("start", lang, cap=cap),
                     reply_markup=start_keyboard(
                         lang, is_admin=user_id in ADMIN_IDS))
        # A message carries only one reply_markup, so the persistent
        # bottom button rides on its own prompt message.
        send_message(chat_id, t("download_prompt", lang),
                     reply_markup=reply_keyboard(lang))
        return
    if not ensure_joined(chat_id, user_id, lang):
        return
    register_user(user_id, lang)
    m = URL_RE.search(text)
    if not m:
        send_message(chat_id, t("need_link", lang))
        return
    url = m.group(0).rstrip(").>,")
    if not is_pornhub_url(url):
        send_message(chat_id, t("only_pornhub", lang))
        return
    status = send_message(chat_id, t("checking", lang))
    status_id = status["result"]["message_id"] if status else None
    info = extract_info(url)
    if not info:
        edit_or_send(chat_id, status_id, t("info_fail", lang),
                     reply_markup=CLEAR_KB)
        return
    title = info.get("title") or "PornHub video"
    duration = info.get("duration") or 0
    mins, secs = divmod(int(duration), 60)
    options, too_big = quality_options(info)
    if not options:
        # No combined mp4: offer a merged video+audio fallback (ffmpeg).
        if not shutil.which("ffmpeg"):
            edit_or_send(chat_id, status_id, t("no_combined", lang),
                         reply_markup=CLEAR_KB)
            return
        fmt = "bv*[height<=720]+ba/b[height<=720]"
        prune_pending()
        token = secrets.token_hex(3)
        PENDING[token] = {"url": url, "fmt": fmt, "height": "720p",
                          "title": title, "chat_id": chat_id,
                          "status_id": status_id, "ts": time.time(),
                          "size": 0}
        save_pending()
        kb = {"inline_keyboard": [[
            {"text": t("merged_label", lang), "style": "primary",
             "callback_data": f"dl:{token}"}]]}
        new_id = edit_or_send(
            chat_id, status_id,
            t("choose", lang, title=title, mins=mins, secs=secs)
            + "\n\n" + t("merged_only", lang), reply_markup=kb)
        if new_id and new_id != status_id:
            PENDING[token]["status_id"] = new_id
            save_pending()
        return
    prune_pending()
    buttons = []
    tokens = []
    for opt in options:
        token = secrets.token_hex(3)
        PENDING[token] = {"url": url, "fmt": opt["format_id"],
                          "height": f"{opt['height']}p",
                          "title": title, "chat_id": chat_id,
                          "status_id": status_id, "ts": time.time(),
                          "size": opt["size"]}
        save_pending()
        tokens.append(token)
        label = f"⬇️ {opt['height']}p — {human_size(opt['size'], lang)}"
        buttons.append([{"text": label, "style": "primary",
                         "callback_data": f"dl:{token}"}])
    kb = {"inline_keyboard": buttons}
    lines = [t("choose", lang, title=title, mins=mins, secs=secs)]
    if too_big:
        big = "، ".join(f"{o['height']}p ({human_size(o['size'], lang)})"
                         for o in too_big)
        lines += ["", t("too_big", lang, big=big)]
    new_id = edit_or_send(chat_id, status_id, "\n".join(lines),
                          reply_markup=kb)
    if new_id and new_id != status_id:
        for token in tokens:
            if token in PENDING:
                PENDING[token]["status_id"] = new_id
        save_pending()


def handle_callback(query):
    data = query.get("data") or ""
    chat_id = query["message"]["chat"]["id"]
    user_id = query["from"]["id"]
    lang = get_lang(user_id, query["from"].get("language_code"))
    if ALLOWED and user_id not in ALLOWED:
        answer_callback(query["id"], t("private", lang))
        return
    if data == "checkjoin":
        if is_member(user_id):
            answer_callback(query["id"])
            register_user(user_id, lang)
            edit_or_send(chat_id, query["message"]["message_id"],
                         t("joined_ok", lang), reply_markup=CLEAR_KB)
            # The gate intercepted /start, so install the bottom
            # button now that the user is in.
            send_message(chat_id, t("download_prompt", lang),
                         reply_markup=reply_keyboard(lang))
        else:
            answer_callback(query["id"], t("not_joined", lang))
            edit_or_send(chat_id, query["message"]["message_id"],
                         t("not_joined", lang) + "\n\n"
                         + t("join", lang),
                         reply_markup=join_keyboard(lang))
        return
    if data == "donate":
        answer_callback(query["id"])
        edit_or_send(chat_id, query["message"]["message_id"],
                     donate_text(lang),
                     reply_markup=donate_keyboard(lang),
                     parse_mode="HTML")
        return
    if data == "home":
        cap = human_size(MAX_BYTES, lang).replace("~", "")
        answer_callback(query["id"])
        edit_or_send(chat_id, query["message"]["message_id"],
                     t("start", lang, cap=cap),
                     reply_markup=start_keyboard(
                         lang, is_admin=user_id in ADMIN_IDS))
        return
    if data == "admin:panel":
        if user_id not in ADMIN_IDS:
            answer_callback(query["id"], t("not_admin", lang))
            return
        answer_callback(query["id"])
        edit_or_send(chat_id, query["message"]["message_id"],
                     t("admin_panel", lang),
                     reply_markup=admin_panel_keyboard(lang))
        return
    if data == "admin:broadcast":
        if user_id not in ADMIN_IDS:
            answer_callback(query["id"], t("not_admin", lang))
            return
        BROADCAST_WAIT[user_id] = (
            chat_id, query["message"]["message_id"])
        answer_callback(query["id"])
        edit_or_send(chat_id, query["message"]["message_id"],
                     t("bc_prompt", lang), reply_markup=CLEAR_KB)
        return
    if data == "admin:channels":
        if user_id not in ADMIN_IDS:
            answer_callback(query["id"], t("not_admin", lang))
            return
        answer_callback(query["id"])
        text_out, kb = channels_view(lang)
        edit_or_send(chat_id, query["message"]["message_id"],
                     text_out, reply_markup=kb)
        return
    if data == "admin:stats":
        if user_id not in ADMIN_IDS:
            answer_callback(query["id"], t("not_admin", lang))
            return
        answer_callback(query["id"])
        ids = ", ".join(sorted(USERS, key=int)) or "—"
        edit_or_send(chat_id, query["message"]["message_id"],
                     t("stats", lang, n=len(USERS), ids=ids),
                     reply_markup={"inline_keyboard": [[
                         {"text": t("back_btn", lang),
                          "callback_data": "admin:panel"}]]})
        return
    if data == "admin:addchannel":
        if user_id not in ADMIN_IDS:
            answer_callback(query["id"], t("not_admin", lang))
            return
        ADDCH_STATE[user_id] = {
            "step": "wait_channel", "ch": "",
            "message_id": query["message"]["message_id"]}
        answer_callback(query["id"])
        edit_or_send(chat_id, query["message"]["message_id"],
                     t("addch_prompt", lang), reply_markup=CLEAR_KB)
        return
    if data.startswith("admin:del:"):
        if user_id not in ADMIN_IDS:
            answer_callback(query["id"], t("not_admin", lang))
            return
        ch = "@" + data[len("admin:del:@"):]
        if ch in CHANNELS:
            del CHANNELS[ch]
            save_channels()
            answer_callback(query["id"])
            text_out, kb = channels_view(lang)
            edit_or_send(chat_id, query["message"]["message_id"],
                         text_out, reply_markup=kb)
        else:
            answer_callback(query["id"], t("ch_not_in_list", lang, ch=ch))
        return
    if data == "bc:send":
        if user_id not in ADMIN_IDS:
            answer_callback(query["id"], t("not_admin", lang))
            return
        if user_id not in BROADCAST_DRAFT:
            answer_callback(query["id"])
            edit_or_send(chat_id, query["message"]["message_id"],
                         t("bc_cancelled", lang),
                         reply_markup=CLEAR_KB, allow_caption=True)
            return
        answer_callback(query["id"])
        edit_or_send(chat_id, query["message"]["message_id"],
                     t("bc_sending", lang), reply_markup=CLEAR_KB,
                     allow_caption=True)
        if not any(int(u) != user_id for u in USERS):
            BROADCAST_DRAFT.pop(user_id, None)
            edit_or_send(chat_id, query["message"]["message_id"],
                         t("bc_no_users", lang),
                         reply_markup=CLEAR_KB, allow_caption=True)
            return
        ok, fail = do_broadcast(user_id, lang)
        edit_or_send(chat_id, query["message"]["message_id"],
                     t("bc_done", lang, ok=ok, fail=fail),
                     reply_markup=CLEAR_KB, allow_caption=True)
        return
    if data == "bc:cancel":
        if user_id not in ADMIN_IDS:
            answer_callback(query["id"], t("not_admin", lang))
            return
        BROADCAST_DRAFT.pop(user_id, None)
        answer_callback(query["id"])
        edit_or_send(chat_id, query["message"]["message_id"],
                     t("bc_cancelled", lang), reply_markup=CLEAR_KB,
                     allow_caption=True)
        return
    if data == "lang:pick":
        edit_or_send(chat_id, query["message"]["message_id"],
                     t("lang_pick", lang), reply_markup=lang_keyboard())
        answer_callback(query["id"])
        return
    if data.startswith("lang:"):
        code = data[5:]
        if code in LANGS:
            USER_LANGS[str(user_id)] = code
            save_user_langs()
            lang = code
            cap = human_size(MAX_BYTES, lang).replace("~", "")
            answer_callback(query["id"])
            edit_or_send(chat_id, query["message"]["message_id"],
                         t("start", lang, cap=cap),
                         reply_markup=start_keyboard(
                             lang, is_admin=user_id in ADMIN_IDS))
            # Refresh the bottom button in the new language.
            send_message(chat_id, t("lang_set", lang),
                         reply_markup=reply_keyboard(lang))
        else:
            answer_callback(query["id"])
        return
    if not data.startswith("dl:"):
        answer_callback(query["id"])
        return
    if not is_member(user_id):
        answer_callback(query["id"], t("join", lang))
        edit_or_send(chat_id, query["message"]["message_id"],
                     t("join", lang), reply_markup=join_keyboard(lang))
        return
    register_user(user_id, lang)
    pending = PENDING.pop(data[3:], None)
    if not pending:
        # A popup (answerCallbackQuery text) vanishes in seconds, so
        # the expiry notice replaces the quality list in place (and
        # its dead buttons go with it).
        answer_callback(query["id"])
        edit_or_send(chat_id, query["message"]["message_id"],
                     t("expired", lang), reply_markup=CLEAR_KB)
        save_pending()
        return
    save_pending()
    answer_callback(query["id"])
    send_downloaded(pending["chat_id"], pending["status_id"],
                    pending["url"], pending["fmt"], pending["title"],
                    pending["height"], lang,
                    total_size=pending.get("size") or 0)


def main():
    print("phdl bot started", flush=True)
    try:
        with open(os.path.join(BASE, "bot.pid"), "w") as f:
            f.write(str(os.getpid()))
    except OSError:
        pass
    offset = None
    while True:
        res = get_updates(offset)
        for upd in res.get("result", []):
            offset = upd["update_id"] + 1
            msg = upd.get("message")
            query = upd.get("callback_query")
            try:
                if query:
                    handle_callback(query)
                elif msg:
                    handle_message(msg)
            except Exception as e:
                print(f"handler error: {e}", flush=True)
                try:
                    cid = (query["message"]["chat"]["id"] if query
                           else msg["chat"]["id"])
                    lang = get_lang(
                        (query["from"]["id"] if query
                         else msg["from"]["id"]))
                    send_message(cid, t("error", lang))
                except Exception:
                    pass


if __name__ == "__main__":
    main()
