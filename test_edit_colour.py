#!/usr/bin/env python3
"""Tests for PHDL edit-in-place navigation + coloured buttons
(12 Dec 2026).

bot.py is copied to a temp dir with a dummy token and empty state.
The Bot API layer is faked at api_json / urlopen level; handler tests
capture send_message vs edit_message to prove navigation edits the
existing message instead of spamming new panels.

Run: python3 test_edit_colour.py
"""
import importlib.util
import io
import json
import os
import shutil
import sys
import tempfile
import urllib.error

HERE = os.path.dirname(os.path.abspath(__file__))
TMP = tempfile.mkdtemp(prefix="phdl-test2-")
shutil.copy(os.path.join(HERE, "bot.py"), os.path.join(TMP, "bot.py"))
with open(os.path.join(TMP, "token.txt"), "w") as f:
    f.write("TESTTOKEN")
for name, data in (("channels.json", {"@TunnelifyChannel": {"target": 0}}),
                   ("users.json", {}), ("user_lang.json", {}),
                   ("pending.json", {})):
    with open(os.path.join(TMP, name), "w") as f:
        json.dump(data, f)

spec = importlib.util.spec_from_file_location(
    "phdl_bot2", os.path.join(TMP, "bot.py"))
bot = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bot)

USER = 111222333
ADMIN = 6701688113
PASSED, FAILED = [], []


def check(name, cond):
    (PASSED if cond else FAILED).append(name)
    print(f"{'PASS' if cond else 'FAIL'}: {name}")


# --- api_json: style-strip retry ------------------------------------
CALLS = []


class FakeResp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def fake_urlopen_factory(failures):
    """failures: list of (code, description) to raise before success."""
    def _open(req, timeout=None):
        CALLS.append(json.loads(req.data.decode()))
        if failures:
            code, desc = failures.pop(0)
            body = json.dumps({"ok": False, "error_code": code,
                               "description": desc}).encode()
            raise urllib.error.HTTPError(
                req.full_url, code, desc, {}, io.BytesIO(body))
        return FakeResp(json.dumps(
            {"ok": True, "result": {"message_id": 9}}).encode())
    return _open


real_urlopen = bot.urllib.request.urlopen
styled = {"chat_id": 1, "text": "x", "reply_markup": {"inline_keyboard": [
    [{"text": "go", "style": "primary", "callback_data": "a"}]]}}

CALLS.clear()
bot.urllib.request.urlopen = fake_urlopen_factory(
    [(400, "Bad Request: can't parse inline keyboard button: "
           "Field \"style\" is not supported")])
r = bot.api_json("sendMessage", styled)
check("style rejected -> stripped + retried once, succeeds",
      r["ok"] and len(CALLS) == 2
      and CALLS[0]["reply_markup"]["inline_keyboard"][0][0]["style"]
      == "primary"
      and "style" not in CALLS[1]["reply_markup"]["inline_keyboard"][0][0])

CALLS.clear()
bot.urllib.request.urlopen = fake_urlopen_factory(
    [(400, "Bad Request: chat not found")])
try:
    bot.api_json("sendMessage", {"chat_id": 1, "text": "x"})
    raised = None
except bot.ApiError as e:
    raised = e
check("plain 400 (no style) raises ApiError with description, no retry",
      raised is not None and "chat not found" in raised.description
      and len(CALLS) == 1)

CALLS.clear()
bot.urllib.request.urlopen = fake_urlopen_factory(
    [(400, "Bad Request: message can't be edited"),
     (400, "Bad Request: message can't be edited")])
try:
    bot.api_json("editMessageText", styled)
    raised = None
except bot.ApiError as e:
    raised = e
check("styled edit failing twice raises after exactly one retry",
      raised is not None and len(CALLS) == 2)
bot.urllib.request.urlopen = real_urlopen

# --- edit_message / edit_or_send / delete_message -------------------
API_LOG = []
API_FAIL = {}


def fake_api(method, params=None, timeout=60, **kw):
    API_LOG.append((method, params))
    if method in API_FAIL:
        raise bot.ApiError(API_FAIL[method], 400)
    return {"ok": True, "result": {"message_id": 77}}


bot.api_json = fake_api
API_FAIL.clear(); API_LOG.clear()
check("edit ok -> True", bot.edit_message(1, 5, "hi") is True)
API_FAIL["editMessageText"] = \
    "Bad Request: message is not modified"
check("not-modified -> True (ignored)",
      bot.edit_message(1, 5, "hi") is True)
API_FAIL["editMessageText"] = \
    "Bad Request: message to edit not found"
check("can't edit -> False, no raise",
      bot.edit_message(1, 5, "hi") is False)
API_FAIL["editMessageText"] = \
    "Bad Request: there is no text in the message to edit"
API_LOG.clear()
check("photo message -> caption edit fallback",
      bot.edit_message(1, 5, "hi", allow_caption=True) is True
      and [m for m, _ in API_LOG]
      == ["editMessageText", "editMessageCaption"])
API_FAIL.clear()
API_FAIL["deleteMessage"] = "Bad Request: message can't be deleted"
check("delete failure ignored -> False",
      bot.delete_message(1, 5) is False)
API_FAIL.clear()

SENT, EDITS = [], []
bot.send_message = lambda chat_id, text, reply_to=None, reply_markup=None, \
    parse_mode=None: SENT.append((chat_id, text, reply_markup)) or \
    {"ok": True, "result": {"message_id": 99}}
EDIT_OK = {"v": True}
bot.edit_message = lambda chat_id, mid, text, reply_markup=None, \
    parse_mode=None, allow_caption=False: \
    EDITS.append((chat_id, mid, text, reply_markup)) or EDIT_OK["v"]
bot.answer_callback = lambda cid, text=None: None
DELETED = []
bot.delete_message = lambda chat_id, mid: DELETED.append((chat_id, mid)) or True
MEMBER = {"v": True}
bot.is_member = lambda user_id: MEMBER["v"]
bot.USER_LANGS[str(USER)] = "fa"
bot.USER_LANGS[str(ADMIN)] = "fa"


def cb(data, uid=USER, mid=5):
    return {"id": "cb1",
            "message": {"message_id": mid, "chat": {"id": uid}},
            "data": data, "from": {"id": uid}}


def msg(text, uid=USER, mid=42):
    return {"message_id": mid, "chat": {"id": uid},
            "from": {"id": uid}, "text": text}


# --- colours ---------------------------------------------------------
jk = bot.join_keyboard("fa")["inline_keyboard"]
check("join channel primary, «عضو شدم» success",
      jk[0][0]["style"] == "primary" and jk[-1][0]["style"] == "success")
bk = bot.broadcast_keyboard("fa")["inline_keyboard"]
check("broadcast confirm success, cancel danger",
      bk[0][0]["style"] == "success" and bk[1][0]["style"] == "danger")
bot.get_chat_member_count = lambda ch: 123
bot.check_channel_goals = lambda: None
_, ck = bot.channels_view("fa")
rows = ck["inline_keyboard"]
check("add-channel primary, delete-channel danger, back plain",
      rows[0][0]["style"] == "primary"
      and rows[1][0]["style"] == "danger"
      and "style" not in rows[-1][0])
check("admin panel broadcast primary",
      bot.admin_panel_keyboard("fa")["inline_keyboard"][0][0]["style"]
      == "primary")
check("start admin button primary, lang/donate plain",
      bot.start_keyboard("fa", is_admin=True)["inline_keyboard"][-1][0]
      ["style"] == "primary"
      and all("style" not in r[0] for r in
              bot.start_keyboard("fa")["inline_keyboard"]))
check("bottom button primary",
      bot.reply_keyboard("fa")["keyboard"][0][0]["style"] == "primary")

# --- callback navigation edits, does not send ------------------------
for name, data, uid in (("donate", "donate", USER),
                        ("home", "home", USER),
                        ("lang:pick", "lang:pick", USER),
                        ("admin:panel", "admin:panel", ADMIN),
                        ("admin:channels", "admin:channels", ADMIN),
                        ("admin:stats", "admin:stats", ADMIN)):
    SENT.clear(); EDITS.clear()
    bot.handle_callback(cb(data, uid=uid))
    check(f"{name} edits in place, sends nothing",
          len(EDITS) == 1 and EDITS[0][1] == 5 and not SENT)

SENT.clear(); EDITS.clear()
bot.handle_callback(cb("admin:del:@TunnelifyChannel", uid=ADMIN))
check("delete channel edits the list in place",
      len(EDITS) == 1 and not SENT
      and "@TunnelifyChannel" not in bot.CHANNELS)
bot.CHANNELS["@TunnelifyChannel"] = {"target": 0}

MEMBER["v"] = False
SENT.clear(); EDITS.clear()
bot.handle_callback(cb("checkjoin"))
check("checkjoin not-joined edits gate, keeps join buttons",
      len(EDITS) == 1 and not SENT
      and bot.t("not_joined", "fa") in EDITS[0][2]
      and EDITS[0][3] == bot.join_keyboard("fa"))
SENT.clear(); EDITS.clear()
bot.handle_callback(cb("dl:deadbe"))
check("dl while not member edits quality msg into join gate",
      len(EDITS) == 1 and not SENT
      and EDITS[0][3] == bot.join_keyboard("fa"))
MEMBER["v"] = True
SENT.clear(); EDITS.clear()
bot.handle_callback(cb("dl:deadbe"))
check("expired quality button edits in place, buttons cleared",
      len(EDITS) == 1 and not SENT
      and EDITS[0][2] == bot.t("expired", "fa")
      and EDITS[0][3] == bot.CLEAR_KB)

# edit impossible -> fresh fallback message, never crash
EDIT_OK["v"] = False
SENT.clear(); EDITS.clear()
bot.handle_callback(cb("donate"))
check("uneditable message -> fallback send",
      len(EDITS) == 1 and len(SENT) == 1
      and "دونیت" in SENT[0][1])
EDIT_OK["v"] = True

# --- quality list: checking message edited, primary buttons ----------
bot.extract_info = lambda url: {
    "title": "Vid", "duration": 60,
    "formats": [
        {"format_id": "h720", "height": 720, "ext": "mp4",
         "vcodec": "avc", "acodec": "aac", "filesize": 10 * 1024 * 1024},
        {"format_id": "h360", "height": 360, "ext": "mp4",
         "vcodec": "avc", "acodec": "aac", "filesize": 5 * 1024 * 1024}]}
SENT.clear(); EDITS.clear()
bot.handle_message(msg("https://www.pornhub.com/view_video.php?viewkey=x"))
check("checking -> quality list edits same message (id 99)",
      len(SENT) == 1 and len(EDITS) == 1 and EDITS[0][1] == 99)
qrows = EDITS[0][3]["inline_keyboard"]
check("quality buttons all primary",
      len(qrows) == 2
      and all(r[0]["style"] == "primary" for r in qrows))

# --- download transition edits quality message, clears buttons -------
bot.resolve_format = lambda url, h, fmt: (fmt, h)


def fake_download(url, fmt, outpath, total=0, on_progress=None):
    with open(outpath, "wb") as f:
        f.write(b"x" * 1024)
    if on_progress:
        on_progress(1024, total)
    return True


bot.download = fake_download
bot.send_video_animated = lambda *a, **k: {"ok": True}
SENT.clear(); EDITS.clear(); DELETED.clear()
ok = bot.send_downloaded(USER, 55, "https://www.pornhub.com/x",
                         "h720", "Vid", "720p", "fa", total_size=2048)
check("download edits quality msg in place, clears buttons, "
      "deletes status after delivery",
      ok and EDITS and EDITS[0][1] == 55
      and EDITS[0][3] == bot.CLEAR_KB
      and all(e[3] == bot.CLEAR_KB for e in EDITS)
      and DELETED == [(USER, 55)] and not SENT)

# --- bottom press: delete attempted, failure ignored ------------------
SENT.clear(); DELETED.clear()
bot.handle_message(msg("📥 دانلود ویدیو"))
check("bottom press deletes user text then prompts",
      DELETED == [(USER, 42)] and len(SENT) == 1)
real_delete = bot.delete_message
bot.delete_message = lambda chat_id, mid: False  # too old etc.
SENT.clear()
bot.handle_message(msg("📥 دانلود ویدیو"))
check("bottom press still prompts when delete fails",
      len(SENT) == 1
      and SENT[0][1] == bot.t("download_prompt", "fa"))
bot.delete_message = real_delete

# --- admin flows edit the panel message -------------------------------
SENT.clear(); EDITS.clear()
bot.handle_callback(cb("admin:addchannel", uid=ADMIN, mid=8))
bot.handle_message(msg("@newchan", uid=ADMIN))
bot.handle_message(msg("500", uid=ADMIN))
check("add-channel flow edits panel through both steps",
      [e[1] for e in EDITS] == [8, 8, 8] and not SENT)
bot.CHANNELS.pop("@newchan", None)

SENT.clear(); EDITS.clear()
bot.handle_callback(cb("admin:broadcast", uid=ADMIN, mid=8))
bot.handle_message(msg("hello all", uid=ADMIN))
check("broadcast preview edits panel, confirm/cancel coloured",
      [e[1] for e in EDITS] == [8, 8] and not SENT
      and EDITS[1][3] == bot.broadcast_keyboard("fa"))
bot.BROADCAST_DRAFT.pop(ADMIN, None)

print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
if FAILED:
    print("FAILED:", FAILED)
sys.exit(1 if FAILED else 0)
