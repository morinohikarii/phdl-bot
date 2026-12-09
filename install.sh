#!/bin/bash
# PHDL bot — install on a fresh Ubuntu/Debian server.
# Run: bash install.sh
set -e
cd "$(dirname "$0")"

# 1. Python + pip
if ! command -v python3 >/dev/null 2>&1; then
  sudo apt-get update -qq && sudo apt-get install -y -qq python3 python3-pip
fi

# 2. yt-dlp + curl_cffi (PornHub needs Chrome impersonation + cookies)
pip3 install --break-system-packages -r requirements.txt

# 3. ffmpeg (video thumbnails + merged fallback quality)
if command -v apt-get >/dev/null 2>&1; then
  sudo apt-get update -qq && sudo apt-get install -y -qq ffmpeg \
    && echo "ffmpeg installed" \
    || echo "ffmpeg NOT installed (optional — only needed for thumbnails and merged quality)"
fi

# 4. Bot token (from @BotFather) — never commit this file
if [ ! -f token.txt ]; then
  echo ""
  echo "توکن ربات رو از BotFather بگیر و توی token.txt بذار:"
  echo "  echo 'PASTE_TOKEN_HERE' > token.txt && chmod 600 token.txt"
  echo ""
fi
[ -f token.txt ] && chmod 600 token.txt

echo "نصب کامل شد — برای اجرا:"
echo "  nohup python3 bot.py > bot.log 2>&1 &"
echo "برای ارسال بالای ۵۰ مگ، سرور لوکال Bot API رو با get-tgapi.py راه بنداز (توضیح در README.md)."
