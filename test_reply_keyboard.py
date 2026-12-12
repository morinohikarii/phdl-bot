#!/usr/bin/env python3
"""Tests for PHDL's persistent bottom button (12 Dec 2026).

bot.py is copied to a temp dir with a dummy token and empty state so
importing it touches no real user data. Telegram sends are captured
by monkeypatching send_message/edit_message/answer_callback, and the
forced-join check by monkeypatching is_member.

Run: python3 test_reply_keyboard.py
"""
import importlib.util
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TMP = tempfile.mkdtemp(prefix="phdl-test-")
shutil.copy(os.path.join(HERE, "bot.py"), os.path.join(TMP, "bot.py"))
with open(os.path.join(TMP, "token.txt"), "w") as f:
    f.write("TESTTOKEN")
for name, data in (("channels.json", {"@TunnelifyChannel": {"target": 0}}),
                   ("users.json", {}), ("user_lang.json", {}),
                   ("pending.json", {})):
    with open(os.path.join(TMP, name), "w") as f:
        json.dump(data, f)

spec = importlib.util.spec_from_file_location(
    "phdl_bot", os.path.join(TMP, "bot.py"))
bot = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bot)

SENT = []    # (chat_id, text, reply_markup)
EDITS = []
bot.send_message = lambda chat_id, text, reply_to=None, reply_markup=None, \
    parse_mode=None: SENT.append((chat_id, text, reply_markup)) or \
    {"ok": True, "result": {"message_id": 1}}
bot.edit_message = lambda chat_id, mid, text, reply_markup=None, \
    parse_mode=None, allow_caption=False: EDITS.append((chat_id, text, reply_markup))
bot.answer_callback = lambda cid, text=None: None
DELETED = []
bot.delete_message = lambda chat_id, mid: DELETED.append((chat_id, mid)) or True
MEMBER = {"v": True}
bot.is_member = lambda user_id: MEMBER["v"]

USER = 111222333
PASSED, FAILED = [], []


def check(name, cond):
    (PASSED if cond else FAILED).append(name)
    print(f"{'PASS' if cond else 'FAIL'}: {name}")


def msg(text, uid=USER, lang_code=None):
    m = {"message_id": 42, "chat": {"id": uid},
         "from": {"id": uid}, "text": text}
    if lang_code:
        m["from"]["language_code"] = lang_code
    return m


def cb(data, uid=USER):
    return {"id": "cb1", "message": {"message_id": 5, "chat": {"id": uid}},
            "data": data, "from": {"id": uid}}


# --- labels + structure --------------------------------------------
check("rk_download labels in 4 languages",
      [bot.STRINGS[l]["rk_download"] for l in ("fa", "en", "ru", "zh")] ==
      ["📥 دانلود ویدیو", "📥 Download video",
       "📥 Скачать видео", "📥 下载视频"])
for lang in ("fa", "en", "ru", "zh"):
    kb = bot.reply_keyboard(lang)
    check(f"reply keyboard single persistent button ({lang})",
          kb["resize_keyboard"] is True and kb["is_persistent"] is True
          and [len(r) for r in kb["keyboard"]] == [1]
          and kb["keyboard"][0][0] ==
          {"text": bot.STRINGS[lang]["rk_download"], "style": "primary"})
    check(f"download_prompt present ({lang})",
          bool(bot.STRINGS[lang].get("download_prompt")))
check("is_download_label matches all 4, rejects others",
      all(bot.is_download_label(bot.STRINGS[l]["rk_download"])
          for l in bot.LANGS)
      and not bot.is_download_label("hello")
      and not bot.is_download_label(""))

# --- /start: inline menu kept + bottom button ----------------------
bot.USER_LANGS[str(USER)] = "fa"
SENT.clear()
bot.handle_message(msg("/start"))
check("/start sends start text with inline keyboard first",
      len(SENT) == 2 and "inline_keyboard" in (SENT[0][2] or {}))
check("/start then prompt with persistent bottom button",
      SENT[1][2] == bot.reply_keyboard("fa")
      and SENT[1][1] == bot.t("download_prompt", "fa"))

# --- button press: prompt, stale-language label, gate --------------
SENT.clear(); DELETED.clear()
bot.handle_message(msg("📥 دانلود ویدیو"))
check("press deletes the user's button text",
      DELETED == [(USER, 42)])
check("press (fa) prompts for a link + refreshes button",
      len(SENT) == 1 and SENT[0][1] == bot.t("download_prompt", "fa")
      and SENT[0][2] == bot.reply_keyboard("fa"))
SENT.clear()
bot.handle_message(msg("📥 Download video"))  # stale en label, user is fa
check("press with stale-language label still prompts (fa)",
      len(SENT) == 1 and SENT[0][1] == bot.t("download_prompt", "fa"))
MEMBER["v"] = False
SENT.clear()
bot.handle_message(msg("📥 دانلود ویدیو"))
check("press while not joined shows join gate, not prompt",
      len(SENT) == 1 and SENT[0][1] == bot.t("join", "fa")
      and "inline_keyboard" in (SENT[0][2] or {}))
MEMBER["v"] = True

# --- language change refreshes button ------------------------------
SENT.clear(); EDITS.clear()
bot.handle_callback(cb("lang:en"))
check("language change edits start inline + refreshes button (en)",
      EDITS and "inline_keyboard" in (EDITS[0][2] or {})
      and len(SENT) == 1 and SENT[0][2] == bot.reply_keyboard("en"))
SENT.clear()
bot.handle_message(msg("📥 Download video"))
check("press (en) prompts in English",
      len(SENT) == 1
      and SENT[0][1] == bot.t("download_prompt", "en"))

# --- checkjoin installs button --------------------------------------
SENT.clear(); EDITS.clear()
bot.handle_callback(cb("checkjoin"))
check("checkjoin success installs bottom button",
      EDITS and len(SENT) == 1
      and SENT[0][2] == bot.reply_keyboard("en"))

with open(os.path.join(HERE, "bot.py"), encoding="utf-8") as f:
    check("no ReplyKeyboardRemove anywhere",
          "ReplyKeyboardRemove" not in f.read())

print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
if FAILED:
    print("FAILED:", FAILED)
sys.exit(1 if FAILED else 0)
