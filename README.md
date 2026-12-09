# PHDL Bot

[English](#english) | [فارسی](#persian)

Telegram bot that downloads PornHub videos: send a link, pick a quality with its size, get the video back.

---

<a id="english"></a>
## English

### Features

- **Quality picker:** after you send a link, the available qualities (240p–1080p) are shown as buttons with their approximate sizes. At download time the quality is resolved again by height (PornHub's format list changes between requests).
- **Correct thumbnail & duration:** duration/dimensions are read with ffprobe, a thumbnail is generated with ffmpeg, and both are passed explicitly to `sendVideo` (the local Bot API server does not compute them itself).
- **Four languages:** Persian / English / Russian / Chinese — auto-detected from the user's Telegram language; `/language` changes it.
- **Multi-channel forced join:** users must join every channel in the list to use the bot. Channels are stored in `channels.json`.
- **Promo channel with a member goal:** `/addchannel @username 500` adds a channel; as soon as it reaches 500 members it is automatically removed from forced join and the admin is notified.
- **Admin panel (inline buttons):** in `/start`, only the admin sees the "🛠 Admin panel" button: send a broadcast, manage forced-join channels, view user stats.
- **Broadcast (ads):** `/broadcast` — send ad text or a photo + preview + confirm → sent to all users; users who blocked the bot are removed from the list.
- **Progress animation:** while downloading, a spinner + progress bar + percent + size updates every few seconds; while uploading, a spinner spins.
- **Donate button:** in `/start`, every user sees a "💝 Donate" button showing the TRON and TON donation addresses as tappable code blocks (`/donate` also works).
- **Up to 2 GB uploads** with a local Bot API server (Telegram's Bot API limit is 50 MB).

### Quick install on a fresh server

```bash
git clone https://github.com/morinohikarii/phdl-bot.git
cd phdl-bot
bash install.sh
echo 'PASTE_TOKEN_HERE' > token.txt && chmod 600 token.txt
nohup python3 bot.py > bot.log 2>&1 &
```

`install.sh` installs: `yt-dlp` + `curl_cffi` (PornHub returns 410 without Chrome impersonation) and `ffmpeg` (thumbnails + merged quality).

> Get the token from `@BotFather`. The token and any other secret never go into git (`.gitignore`).

### Config files (all optional except `token.txt`)

| File | What it is |
|---|---|
| `token.txt` | Bot token from BotFather (chmod 600) — **required** |
| `allowed.txt` | Restrict the bot to a few Telegram numeric IDs (one per line); empty = open to everyone |
| `api_base.txt` | Local Bot API server address, e.g. `http://127.0.0.1:8081`; if missing, `api.telegram.org` is used |
| `max_mb.txt` | Upload cap in MB, e.g. `1900`; default 48 |
| `channels.json` | Forced-join channels; if missing, it is created with the default channel |

### Uploads over 50 MB (local Bot API server)

1. Create an app at [my.telegram.org/apps](https://my.telegram.org/apps) and get `api_id` / `api_hash`.
2. Download the local server binary:
   ```bash
   python3 get-tgapi.py   # fetches the telegram-bot-api binary from Docker Hub
   ```
3. Run it (on Ubuntu the binary is musl-linked — run it with the musl loader, see `DEPLOY.md`):
   ```bash
   export TELEGRAM_API_ID=... TELEGRAM_API_HASH=...
   ./tgapi/lib/ld-musl-x86_64.so.1 --library-path ./tgapi/lib \
     ./tgapi/telegram-bot-api --local --http-port 8081 \
     --dir ./tgapi/work --log ./tgapi/botapi.log
   ```
4. In the bot folder:
   ```bash
   echo 'http://127.0.0.1:8081' > api_base.txt
   echo '1900' > max_mb.txt
   ```

Full details in `DEPLOY.md`.

### Admin panel

Only the admin's numeric ID (in `bot.py` — `ADMIN_IDS`) sees the panel. In `/start`:

- **📣 Send broadcast** — send the ad text or photo, confirm the preview.
- **📢 Forced-join channels** — list + "➕ Add channel" (asks for the username first, then the member goal) + "❌ Remove" for each channel.
- **📊 User stats** — user count and IDs.

Text commands also work: `/broadcast`, `/stats`, `/addchannel @username [goal]`, `/delchannel @username`, `/channels`.

> To add a promo channel, the bot must be an **admin of that channel** — otherwise Telegram does not let it check membership.

### Free hosting (Enzonic)

The `enzonic-deploy/` folder is a ready package for Enzonic's free tier: `bot.py` + `requirements.txt` + `.env.example` + `README-fa.md` (step-by-step guide in Persian). Limitation: without a local Bot API server the upload cap is 48 MB.

### Layout

```
bot.py            # the bot (stdlib only + external yt-dlp/curl_cffi/ffmpeg)
install.sh        # dependency installer
requirements.txt  # yt-dlp, curl_cffi
get-tgapi.py      # downloads the local Bot API server binary from Docker Hub
DEPLOY.md         # deploy notes and hard-won lessons
phdl-logo.png     # bot logo (orange download arrow on black)
enzonic-deploy/   # ready package for Enzonic
```

### Notes

- Safe restart only via the pidfile: `kill $(cat bot.pid)` — never `pkill -f` (it kills your own SSH command too).
- After a server restart (Altare console), restart the local Bot API server first, then the bot, both manually.
- `ADMIN_IDS` and the default channel are at the top of `bot.py`; change them for your own use.

### Donate

If this bot is useful to you, you can support it:

- **TRON (TRX / USDT-TRC20):** `TFpP1DWfTKLVjNRLkz8hQGaNUp7XRPuk9g`
- **TON:** `UQAvj384oQ59SNXKJcS204zKLzqle-n4W5sWbmZ7Ujsm1XC1`

---

<a id="persian"></a>
## فارسی

ربات تلگرام `@dlPhubbot`: لینک ویدیوی PornHub رو می‌فرستی، کیفیت رو با حجمش انتخاب می‌کنی، ویدیو رو برمی‌گردونه.

### قابلیت‌ها

- **انتخاب کیفیت:** بعد از فرستادن لینک، کیفیت‌های موجود (240p تا 1080p) با حجم تقریبی‌شون به‌صورت دکمه نشون داده می‌شن؛ موقع دانلود کیفیت بر اساس ارتفاع دوباره پیدا می‌شه (لیست فرمت پورن‌هاب بین دو درخواست عوض می‌شه).
- **عکس و مدت درست:** مدت/ابعاد با ffprobe خوانده و بندانگشتی با ffmpeg ساخته می‌شه و صریح در `sendVideo` فرستاده می‌شه (سرور لوکال Bot API خودش این‌ها رو حساب نمی‌کنه).
- **چهار زبانه:** فارسی / انگلیسی / روسی / چینی — زبان از تلگرام کاربر تشخیص داده می‌شه؛ `/language` عوضش می‌کنه.
- **جوین اجباری چندکاناله:** کاربر باید عضو همه‌ی کانال‌های لیست باشه. کانال‌ها در `channels.json` ذخیره می‌شن.
- **کانال تبلیغاتی با هدف ممبر:** با `/addchannel @username 500` کانال اضافه می‌شه؛ به‌محض رسیدن به ۵۰۰ عضو، خودکار از جوین اجباری حذف می‌شه و به ادمین خبر داده می‌شه.
- **پنل ادمین (دکمه‌ی شیشه‌ای):** در `/start` فقط ادمین دکمه‌ی «🛠 پنل ادمین» رو می‌بینه: ارسال پیام همگانی، مدیریت کانال‌های جوین، آمار کاربران.
- **ارسال همگانی (تبلیغات):** `/broadcast` — متن یا عکس تبلیغ + پیش‌نمایش + تأیید → ارسال به همه‌ی کاربران؛ بلاک‌کننده‌ها از لیست حذف می‌شن.
- **انیمیشن پیشرفت:** موقع دانلود اسپینر + نوار پیشرفت + درصد + حجم؛ موقع ارسال هم اسپینر می‌چرخه.
- **دکمه‌ی دونیت:** در `/start` همه‌ی کاربرها دکمه‌ی «💝 دونیت» رو می‌بینن که آدرس‌های دونیت ترون و تون رو به‌صورت کپی‌شدنی نشون می‌ده (`/donate` هم کار می‌کنه).
- **سقف ارسال تا ۲ گیگ** با سرور لوکال Bot API (پیش‌فرض Bot API تلگرام ۵۰ مگه).

### نصب سریع روی سرور تازه

```bash
git clone https://github.com/morinohikarii/phdl-bot.git
cd phdl-bot
bash install.sh
echo 'PASTE_TOKEN_HERE' > token.txt && chmod 600 token.txt
nohup python3 bot.py > bot.log 2>&1 &
```

`install.sh` نصب می‌کنه: `yt-dlp` + `curl_cffi` (پورن‌هاب بدون impersonation کروم 410 می‌ده) و `ffmpeg` (بندانگشتی + کیفیت ترکیبی).

> توکن رو از `@BotFather` بگیر. توکن و هیچ فایل محرمانه‌ی دیگه‌ای هیچ‌وقت توی گیت نمی‌ره (`.gitignore`).

### فایل‌های تنظیم (همه اختیاری، به‌جز `token.txt`)

| فایل | چی هست |
|---|---|
| `token.txt` | توکن ربات از BotFather (chmod 600) — **اجباری** |
| `allowed.txt` | محدود کردن ربات به چند آیدی عددی تلگرام (هر خط یکی)؛ خالی = باز برای همه |
| `api_base.txt` | آدرس سرور لوکال Bot API، مثلاً `http://127.0.0.1:8081`؛ نبودش = `api.telegram.org` |
| `max_mb.txt` | سقف ارسال به مگابایت، مثلاً `1900`؛ پیش‌فرض ۴۸ |
| `channels.json` | کانال‌های جوین اجباری؛ اگر نباشه با کانال پیش‌فرض ساخته می‌شه |

### ارسال بالای ۵۰ مگ (سرور لوکال Bot API)

1. در [my.telegram.org/apps](https://my.telegram.org/apps) یه اپ بساز و `api_id` / `api_hash` بگیر.
2. باینری سرور لوکال رو دانلود کن:
   ```bash
   python3 get-tgapi.py   # باینری telegram-bot-api رو از Docker Hub می‌گیره
   ```
3. اجراش کن (روی اوبونتو باینری musl هست — با لودر musl اجراش کن، مثل `DEPLOY.md`):
   ```bash
   export TELEGRAM_API_ID=... TELEGRAM_API_HASH=...
   ./tgapi/lib/ld-musl-x86_64.so.1 --library-path ./tgapi/lib \
     ./tgapi/telegram-bot-api --local --http-port 8081 \
     --dir ./tgapi/work --log ./tgapi/botapi.log
   ```
4. توی پوشه‌ی ربات:
   ```bash
   echo 'http://127.0.0.1:8081' > api_base.txt
   echo '1900' > max_mb.txt
   ```

جزئیات کامل در `DEPLOY.md`.

### پنل ادمین

فقط آیدی عددی ادمین (در `bot.py` — `ADMIN_IDS`) پنل رو می‌بینه. در `/start`:

- **📣 ارسال پیام همگانی** — متن یا عکس تبلیغ رو بفرست، پیش‌نمایش رو تأیید کن.
- **📢 کانال‌های جوین اجباری** — لیست + «➕ اضافه کردن کانال» (اول یوزرنیم، بعد هدف ممبر) + «❌ حذف» برای هر کانال.
- **📊 آمار کاربران** — تعداد و آیدی کاربرها.

دستورهای متنی هم کار می‌کنن: `/broadcast` ،`/stats` ،`/addchannel @username [هدف]` ،`/delchannel @username` ،`/channels`.

> برای اضافه کردن کانال تبلیغاتی، ربات باید **ادمین اون کانال** باشه؛ وگرنه تلگرام اجازه‌ی چک کردن عضویت رو نمی‌ده.

### هاست رایگان (Enzonic)

پوشه‌ی `enzonic-deploy/` نسخه‌ی آماده برای هاست رایگان Enzonic هست: `bot.py` + `requirements.txt` + `.env.example` + `README-fa.md` (آموزش قدم‌به‌قدم فارسی). محدودیت: بدون سرور لوکال Bot API سقف ارسال ۴۸ مگه.

### ساختار

```
bot.py            # ربات (فقط stdlib + yt-dlp/curl_cffi/ffmpeg بیرونی)
install.sh        # نصب وابستگی‌ها
requirements.txt  # yt-dlp, curl_cffi
get-tgapi.py      # دانلود باینری سرور لوکال Bot API از Docker Hub
DEPLOY.md         # یادداشت‌های دیپلوی و درس‌های مهم
phdl-logo.png     # لوگوی ربات (فلش دانلود نارنجی روی مشکی)
enzonic-deploy/   # نسخه‌ی آماده برای Enzonic
```

### نکته‌ها

- ری‌استارت امن فقط با pidfile: `kill $(cat bot.pid)` — هرگز `pkill -f` نزن (خودِ دستور SSH رو هم می‌کشه).
- بعد از ری‌استارت سرور (کنسول Altare)، سرور لوکال Bot API و بعد ربات باید دستی دوباره استارت بشن.
- `ADMIN_IDS` و کانال پیش‌فرض در بالای `bot.py` هستن؛ برای استفاده‌ی خودت عوضشون کن.

### دونیت

اگه این ربات به کارت اومد، می‌تونی حمایتش کنی:

- **ترون (TRX / USDT-TRC20):** `TFpP1DWfTKLVjNRLkz8hQGaNUp7XRPuk9g`
- **تون (TON):** `UQAvj384oQ59SNXKJcS204zKLzqle-n4W5sWbmZ7Ujsm1XC1`
