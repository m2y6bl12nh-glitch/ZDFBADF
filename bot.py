import os
import json
import time
import html
import sqlite3
import secrets
import threading
import urllib.parse
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

TOKEN = os.environ.get("BOT_TOKEN", "8867249016:AAFfTZfAJYMZ7Sqy-JSkLqMwsvJzkvFYrxw")
ADMIN_ID = int(os.environ.get("ADMIN_ID", "16739"))
ADMIN_ALIAS = os.environ.get("ADMIN_ALIAS", "صاحب الرابط")
DATA_DIR = os.environ.get("DATA_DIR", os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(DATA_DIR, "saraha.db")
API = "https://api.telegram.org/bot" + TOKEN + "/"

BTN_CANCEL = "🚫 الغاء إرسال الرسائل"

BOT_USERNAME = ""

T_START = (
    "◾ أهلاً بك:\n\n"
    "▪️ بوت صارحني\n\n"
    "◽ احصل على نقد بنّاء بسرية تامة من زملائك في العمل وأصدقائك.\n\n"
    "🔗 احصل على الرابط الخاص بك .\n"
    "❤️ إقرأ ما كتبه الناس عنك .\n"
    "⚙️ أوامر البوت - /help"
)

T_HELP = (
    "🌟 بعض الأوامر الخاصة بك:\n\n"
    "💬 للرد على أي رسالة وصلتك : قم بالرد عليها مباشرة داخل البوت ، والهوية تبقى مخفية للطرفين .\n\n"
    "▪️ /ban - حظر - مع الرد على الرسالة\n"
    "◾ /unban - رفع الحظر - مع الرد على الرسالة\n"
    "⚪ /unbanall - لرفع الحظر عن جميع المحظورين\n"
    "⚠️ /report - للابلاغ عن محتوى مخالف لشروط الاستخدام\n"
    "🔗 /link - لإنشاء رابط صراحة خاص بك\n"
    "🚪 /exit - للخروج من رابط الصراحة الذي دخلت إليه\n"
    "🔒 /privacy - لقراءة سياسة الخصوصية بوت صارحني\n"
    "📜 /termsofuse - لقراءة شروط إستخدام بوت صارحني"
)

T_PRIVACY = (
    "🔒 سياسة الخصوصية - بوت صارحني\n\n"
    "▪️ لا يتم إظهار اسمك ولا معرّفك ولا رقمك لصاحب الرابط عند إرسال رسالة صراحة .\n"
    "▪️ نحتفظ فقط بالحد الأدنى من البيانات اللازمة لعمل البوت : رقم حسابك ورابطك الخاص وقائمة المحظورين لديك .\n"
    "▪️ محتوى الرسائل يمرّ عبر البوت لإيصاله إلى صاحب الرابط فقط ، ولا يُستخدم لأي غرض آخر .\n"
    "▪️ يمكن لإدارة البوت الاطلاع على الرسائل المُبلَّغ عنها عبر أمر /report للتحقق من المخالفات .\n"
    "▪️ باستخدامك البوت فأنت توافق على هذه السياسة ."
)

T_TERMS = (
    "📜 شروط الإستخدام - بوت صارحني\n\n"
    "▪️ البوت مخصص للنقد البنّاء والرسائل المحترمة .\n"
    "▪️ يُمنع منعاً باتاً إرسال السب أو التهديد أو الابتزاز أو المحتوى الإباحي أو المخالف .\n"
    "▪️ يُمنع استخدام البوت للإزعاج أو الإسبام أو نشر الروابط المشبوهة .\n"
    "▪️ من حق أي مستخدم حظرك من الكتابة إليه في أي وقت عبر أمر /ban .\n"
    "▪️ المخالفة تعرّض حسابك للحظر الدائم من البوت .\n"
    "▪️ كل مستخدم مسؤول مسؤولية كاملة عن المحتوى الذي يرسله ."
)

T_ENTER = (
    "◾ اهلاً بك ..\n\n"
    "◾ سوف يتم إرسال الرسالة الى ( {name} ) بسرية تامة .\n\n"
    "◾ صارحني انا مستعد لمواجهة الصراحة .\n\n"
    "◾ اكتب ماتريد في هذه المحادثة وسوف يتم إرسالها إلى ( {name} )\n\n"
    "💡 عند الانتهاء قم بالضغط على زر ( 🚫 الغاء إرسال الرسائل )"
)

LOCK = threading.RLock()


def open_db():
    global DB_PATH
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        return sqlite3.connect(DB_PATH, check_same_thread=False)
    except Exception as e:
        alt = os.path.join(os.path.dirname(os.path.abspath(__file__)), "saraha.db")
        print("db fallback (" + repr(e) + ") -> " + alt, flush=True)
        DB_PATH = alt
        return sqlite3.connect(DB_PATH, check_same_thread=False)


DB = open_db()
DB.execute("PRAGMA journal_mode=WAL")

USER_LOCKS = {}
ULOCK = threading.Lock()


def user_lock(uid):
    with ULOCK:
        lk = USER_LOCKS.get(uid)
        if lk is None:
            lk = threading.RLock()
            USER_LOCKS[uid] = lk
        return lk


def setup():
    with LOCK:
        DB.executescript(
            "CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, name TEXT, uname TEXT,"
            " code TEXT UNIQUE, joined INTEGER, got INTEGER DEFAULT 0, sent INTEGER DEFAULT 0);"
            "CREATE TABLE IF NOT EXISTS bans(owner INTEGER, target INTEGER, PRIMARY KEY(owner, target));"
            "CREATE TABLE IF NOT EXISTS sess(uid INTEGER PRIMARY KEY, owner INTEGER, since INTEGER);"
            "CREATE TABLE IF NOT EXISTS mapm(owner INTEGER, mid INTEGER, sender INTEGER, ts INTEGER,"
            " PRIMARY KEY(owner, mid));"
            "CREATE TABLE IF NOT EXISTS cfg(k TEXT PRIMARY KEY, v TEXT);"
        )
        try:
            DB.execute("ALTER TABLE mapm ADD COLUMN oside INTEGER DEFAULT 1")
        except sqlite3.OperationalError:
            pass
        DB.commit()


def qall(sql, args=()):
    with LOCK:
        return DB.execute(sql, args).fetchall()


def qone(sql, args=()):
    with LOCK:
        return DB.execute(sql, args).fetchone()


def run(sql, args=()):
    with LOCK:
        c = DB.execute(sql, args)
        DB.commit()
        return c


def cfg_get(k, d=""):
    r = qone("SELECT v FROM cfg WHERE k=?", (k,))
    return r[0] if r else d


def cfg_set(k, v):
    run("INSERT INTO cfg(k,v) VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", (k, str(v)))


def api(method, **params):
    data = {}
    for k, v in params.items():
        if v is None:
            continue
        data[k] = json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list, bool)) else v
    body = urllib.parse.urlencode(data).encode("utf-8")
    req = urllib.request.Request(API + method, data=body)
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                out = json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            try:
                out = json.loads(e.read().decode("utf-8"))
            except Exception:
                out = {"ok": False, "description": str(e)}
        except Exception as e:
            return {"ok": False, "description": str(e)}
        if out.get("ok"):
            return out
        if out.get("error_code") == 429:
            time.sleep(int(out.get("parameters", {}).get("retry_after", 2)) + 1)
            continue
        return out
    return {"ok": False, "description": "flood"}


def send(chat, text, kb=None):
    return api("sendMessage", chat_id=chat, text=text, parse_mode="HTML",
               reply_markup=kb, disable_web_page_preview=True)


def edit(chat, mid, text, kb=None):
    r = api("editMessageText", chat_id=chat, message_id=mid, text=text, parse_mode="HTML",
            reply_markup=kb, disable_web_page_preview=True)
    if not r.get("ok") and "not modified" not in (r.get("description") or ""):
        return send(chat, text, kb)
    return r


def esc(s):
    return html.escape(s or "")


def kb_main():
    return {"inline_keyboard": [
        [{"text": "🌐 إنشاء رابط خاص", "callback_data": "link"}],
        [{"text": "⚙️ الإعدادات", "callback_data": "set"},
         {"text": "📜 الأوامر", "callback_data": "help"}],
    ]}


def kb_cancel():
    return {"keyboard": [[{"text": BTN_CANCEL}]], "resize_keyboard": True, "is_persistent": True}


def kb_remove():
    return {"remove_keyboard": True}


def full_name(u):
    n = (u.get("first_name") or "").strip()
    l = (u.get("last_name") or "").strip()
    if l:
        n = n + " " + l
    return n or "مستخدم"


def touch_user(u):
    uid = u["id"]
    name = full_name(u)
    uname = u.get("username") or ""
    row = qone("SELECT id FROM users WHERE id=?", (uid,))
    if row:
        run("UPDATE users SET name=?, uname=? WHERE id=?", (name, uname, uid))
    else:
        run("INSERT INTO users(id,name,uname,joined) VALUES(?,?,?,?)", (uid, name, uname, int(time.time())))


def get_code(uid):
    r = qone("SELECT code FROM users WHERE id=?", (uid,))
    if r and r[0]:
        return r[0]
    while True:
        code = secrets.token_urlsafe(8).replace("=", "")
        if not qone("SELECT id FROM users WHERE code=?", (code,)):
            run("UPDATE users SET code=? WHERE id=?", (code, uid))
            return code


def link_of(uid):
    return "https://t.me/" + BOT_USERNAME + "?start=" + get_code(uid)


def display_name(uid):
    if uid == ADMIN_ID:
        return ADMIN_ALIAS
    r = qone("SELECT name FROM users WHERE id=?", (uid,))
    return (r[0] if r and r[0] else "مستخدم")


def show_sender_on():
    return cfg_get("show_sender", "1") == "1"


def is_banned(owner, target):
    return qone("SELECT 1 FROM bans WHERE owner=? AND target=?", (owner, target)) is not None


def sess_of(uid):
    r = qone("SELECT owner FROM sess WHERE uid=?", (uid,))
    return r[0] if r else None


def sess_set(uid, owner):
    run("INSERT INTO sess(uid,owner,since) VALUES(?,?,?) ON CONFLICT(uid) DO UPDATE SET owner=excluded.owner, since=excluded.since",
        (uid, owner, int(time.time())))


def sess_clear(uid):
    run("DELETE FROM sess WHERE uid=?", (uid,))


def map_add(chat, mid, peer, oside=1):
    run("INSERT OR REPLACE INTO mapm(owner,mid,sender,ts,oside) VALUES(?,?,?,?,?)",
        (chat, mid, peer, int(time.time()), oside))


def map_get(chat, mid):
    r = qone("SELECT sender, COALESCE(oside,1) FROM mapm WHERE owner=? AND mid=?", (chat, mid))
    return (r[0], r[1]) if r else None


def send_link(chat, mid=None):
    url = link_of(chat)
    txt = ("🌐 هذا هو رابطك الخاص :\n\n"
           "<code>" + esc(url) + "</code>\n\n"
           "▪️ انشره في حسابك أو أرسله لأصدقائك وزملائك .\n"
           "▪️ كل من يفتح الرابط يستطيع أن يصارحك بسرية تامة .\n"
           "▪️ الرسائل تصلك هنا مباشرة في هذه المحادثة .")
    share = "https://t.me/share/url?url=" + urllib.parse.quote(url) + "&text=" + urllib.parse.quote("صارحني بما تريد بسرية تامة 👌")
    kb = {"inline_keyboard": [
        [{"text": "📤 مشاركة الرابط", "url": share}],
        [{"text": "🔙 رجوع", "callback_data": "home"}],
    ]}
    if mid:
        edit(chat, mid, txt, kb)
    else:
        send(chat, txt, kb)


def settings_view(uid):
    if uid == ADMIN_ID:
        state = "✅ مفعّل" if show_sender_on() else "❌ معطّل"
        users = qone("SELECT COUNT(*) FROM users")[0]
        msgs = qone("SELECT COALESCE(SUM(got),0) FROM users")[0]
        txt = ("⚙️ إعدادات المالك\n\n"
               "👤 إظهار اسم المرسل : " + state + "\n"
               "◽ عند تفعيله تظهر لك هوية من أرسل لك ، وهذه الميزة لك وحدك .\n\n"
               "📊 عدد المستخدمين : <b>" + str(users) + "</b>\n"
               "📥 مجموع الرسائل الموصَّلة : <b>" + str(msgs) + "</b>")
        kb = {"inline_keyboard": [
            [{"text": "👤 إظهار اسم المرسل : " + ("✅" if show_sender_on() else "❌"), "callback_data": "toggle"}],
            [{"text": "🔓 رفع الحظر عن الجميع", "callback_data": "unbanall"}],
            [{"text": "🔙 رجوع", "callback_data": "home"}],
        ]}
        return txt, kb
    got = qone("SELECT got FROM users WHERE id=?", (uid,))
    got = got[0] if got else 0
    bans = qone("SELECT COUNT(*) FROM bans WHERE owner=?", (uid,))[0]
    txt = ("⚙️ الإعدادات\n\n"
           "🔗 رابطك الخاص :\n<code>" + esc(link_of(uid)) + "</code>\n\n"
           "📥 عدد الرسائل التي وصلتك : <b>" + str(got) + "</b>\n"
           "🚫 عدد المحظورين لديك : <b>" + str(bans) + "</b>")
    kb = {"inline_keyboard": [
        [{"text": "🔓 رفع الحظر عن الجميع", "callback_data": "unbanall"}],
        [{"text": "🔙 رجوع", "callback_data": "home"}],
    ]}
    return txt, kb


def deliver(m, uid, owner):
    if is_banned(owner, uid):
        sess_clear(uid)
        send(uid, "🚫 لقد تم حظرك من قبل صاحب هذا الرابط ، لا يمكنك مراسلته .", kb_remove())
        return
    tip = "\n\n💬 للرد عليه بسرية تامة : قم بالرد على هذه الرسالة .\n🚫 للحظر : قم بالرد بالأمر /ban"
    if uid == ADMIN_ID or owner != ADMIN_ID or not show_sender_on():
        header = "📩 وصلتك رسالة جديدة بسرية تامة ." + tip
    else:
        u = qone("SELECT name, uname FROM users WHERE id=?", (uid,))
        nm = esc(u[0] if u else "مستخدم")
        un = ("@" + u[1]) if u and u[1] else "لا يوجد"
        header = ("📩 وصلتك رسالة جديدة\n\n"
                  "👤 المرسل : <a href=\"tg://user?id=" + str(uid) + "\">" + nm + "</a>\n"
                  "🔗 المعرّف : " + esc(un) + "\n"
                  "🆔 الآيدي : <code>" + str(uid) + "</code>" + tip)
    r1 = send(owner, header)
    if not r1.get("ok"):
        send(uid, "⚠️ تعذّر إيصال رسالتك إلى صاحب الرابط ، ربما أوقف البوت .")
        return
    kb = {"inline_keyboard": [[{"text": "🚫 حظر المرسل", "callback_data": "ban:" + str(uid)}]]}
    r2 = api("copyMessage", chat_id=owner, from_chat_id=uid, message_id=m["message_id"], reply_markup=kb)
    if not r2.get("ok"):
        send(uid, "⚠️ تعذّر إرسال هذا النوع من المحتوى ، جرّب رسالة أخرى .")
        return
    map_add(owner, r1["result"]["message_id"], uid, 1)
    map_add(owner, r2["result"]["message_id"], uid, 1)
    run("UPDATE users SET got=COALESCE(got,0)+1 WHERE id=?", (owner,))
    run("UPDATE users SET sent=COALESCE(sent,0)+1 WHERE id=?", (uid,))
    send(uid, "✅ تم إرسال رسالتك بنجاح وبسرية تامة .\n\n◾ تستطيع إرسال المزيد ، أو الضغط على زر ( " + BTN_CANCEL + " ) للخروج .", kb_cancel())


def reply_back(m, uid, target):
    if is_banned(target, uid):
        send(uid, "🚫 لا يمكنك مراسلة هذا الشخص .")
        return
    head = ("📬 وصلك رد من ( " + esc(display_name(uid)) + " )\n\n"
            "💬 للرد عليه : قم بالرد على هذه الرسالة ، وهويتك تبقى مخفية .")
    r1 = send(target, head)
    if not r1.get("ok"):
        send(uid, "⚠️ تعذّر إيصال ردّك ، ربما أوقف الطرف الآخر البوت .")
        return
    r2 = api("copyMessage", chat_id=target, from_chat_id=uid, message_id=m["message_id"])
    if not r2.get("ok"):
        send(uid, "⚠️ تعذّر إرسال هذا النوع من المحتوى ، جرّب رسالة أخرى .")
        return
    map_add(target, r1["result"]["message_id"], uid, 0)
    map_add(target, r2["result"]["message_id"], uid, 0)
    send(uid, "✅ تم إرسال ردّك بنجاح .")


def cmd_start(m, uid, payload):
    payload = (payload or "").strip()
    if payload:
        code = payload.split()[0]
        r = qone("SELECT id FROM users WHERE code=?", (code,))
        if not r:
            send(uid, "⚠️ هذا الرابط غير صحيح أو لم يعد موجوداً .", kb_remove())
            return
        owner = r[0]
        if owner == uid:
            sess_clear(uid)
            send(uid, "◾ هذا هو رابطك الخاص بك ، أرسله لغيرك ليصارحوك .", kb_remove())
            send_link(uid)
            return
        if is_banned(owner, uid):
            sess_clear(uid)
            send(uid, "🚫 لقد تم حظرك من قبل صاحب هذا الرابط ، لا يمكنك مراسلته .", kb_remove())
            return
        sess_set(uid, owner)
        nm = esc(display_name(owner))
        send(uid, T_ENTER.format(name=nm), kb_cancel())
        return
    sess_clear(uid)
    send(uid, T_START, kb_main())


def cmd_exit(uid):
    if sess_of(uid) is None:
        send(uid, "◾ أنت لست داخل أي رابط صراحة حالياً .", kb_remove())
    else:
        sess_clear(uid)
        send(uid, "🚪 تم إلغاء إرسال الرسائل والخروج من الرابط .", kb_remove())
    send(uid, T_START, kb_main())


def cmd_ban(m, uid, unban=False):
    r = m.get("reply_to_message")
    if not r:
        send(uid, "⚠️ استخدم هذا الأمر بالرد على الرسالة التي وصلتك .")
        return
    info = map_get(uid, r["message_id"])
    if not info:
        send(uid, "⚠️ لم أتعرّف على المرسل ، تأكد من الرد على رسالة وصلتك عبر البوت .")
        return
    target = info[0]
    if unban:
        run("DELETE FROM bans WHERE owner=? AND target=?", (uid, target))
        send(uid, "✅ تم رفع الحظر عن هذا المرسل .")
    else:
        run("INSERT OR IGNORE INTO bans(owner,target) VALUES(?,?)", (uid, target))
        run("DELETE FROM sess WHERE uid=? AND owner=?", (target, uid))
        send(uid, "🚫 تم حظر هذا المرسل ، لن يستطيع مراسلتك مرة أخرى .")


def cmd_unbanall(uid):
    n = qone("SELECT COUNT(*) FROM bans WHERE owner=?", (uid,))[0]
    run("DELETE FROM bans WHERE owner=?", (uid,))
    send(uid, "🔓 تم رفع الحظر عن " + str(n) + " من المحظورين لديك .")


def cmd_report(m, uid):
    r = m.get("reply_to_message")
    if not r:
        send(uid, "⚠️ استخدم هذا الأمر بالرد على الرسالة المخالفة التي وصلتك .")
        return
    mi = map_get(uid, r["message_id"])
    if not mi:
        send(uid, "⚠️ لم أتعرّف على المرسل ، تأكد من الرد على رسالة وصلتك عبر البوت .")
        return
    target = mi[0]
    info = ("⚠️ بلاغ جديد\n\n"
            "👤 المُبلِّغ : <code>" + str(uid) + "</code>\n"
            "🚫 المُبلَّغ عنه : <code>" + str(target) + "</code>")
    ok = send(ADMIN_ID, info).get("ok")
    if ok:
        api("copyMessage", chat_id=ADMIN_ID, from_chat_id=uid, message_id=r["message_id"])
    send(uid, "✅ تم إرسال البلاغ إلى إدارة البوت ، شكراً لك .")


def on_message(m):
    if m.get("chat", {}).get("type") != "private":
        return
    frm = m.get("from") or {}
    if frm.get("is_bot"):
        return
    uid = frm["id"]
    touch_user(frm)
    text = m.get("text") or ""
    if text.startswith("/"):
        parts = text.split(None, 1)
        cmd = parts[0].split("@")[0].lower()
        payload = parts[1] if len(parts) > 1 else ""
        if cmd == "/start":
            cmd_start(m, uid, payload)
        elif cmd == "/help":
            send(uid, T_HELP, kb_main())
        elif cmd == "/link":
            send_link(uid)
        elif cmd == "/exit":
            cmd_exit(uid)
        elif cmd == "/ban":
            cmd_ban(m, uid, False)
        elif cmd == "/unban":
            cmd_ban(m, uid, True)
        elif cmd == "/unbanall":
            cmd_unbanall(uid)
        elif cmd == "/report":
            cmd_report(m, uid)
        elif cmd == "/privacy":
            send(uid, T_PRIVACY)
        elif cmd == "/termsofuse":
            send(uid, T_TERMS)
        elif cmd == "/settings":
            t, k = settings_view(uid)
            send(uid, t, k)
        elif cmd == "/id":
            send(uid, "🆔 الآيدي الخاص بك :\n<code>" + str(uid) + "</code>")
        else:
            send(uid, "⚠️ أمر غير معروف ، اكتب /help لعرض الأوامر .")
        return
    if text.strip() == BTN_CANCEL:
        cmd_exit(uid)
        return
    rep = m.get("reply_to_message")
    if rep:
        info = map_get(uid, rep["message_id"])
        if info:
            peer, oside = info
            if oside:
                reply_back(m, uid, peer)
            else:
                deliver(m, uid, peer)
            return
    owner = sess_of(uid)
    if owner is None:
        send(uid, T_START, kb_main())
        return
    deliver(m, uid, owner)


def on_callback(c):
    uid = c["from"]["id"]
    touch_user(c["from"])
    data = c.get("data") or ""
    msg = c.get("message") or {}
    mid = msg.get("message_id")
    note = ""
    if data == "link":
        send_link(uid, mid)
    elif data == "home":
        edit(uid, mid, T_START, kb_main())
    elif data == "help":
        edit(uid, mid, T_HELP, {"inline_keyboard": [[{"text": "🔙 رجوع", "callback_data": "home"}]]})
    elif data == "set":
        t, k = settings_view(uid)
        edit(uid, mid, t, k)
    elif data == "toggle":
        if uid != ADMIN_ID:
            note = "هذه الميزة لمالك البوت فقط"
        else:
            cfg_set("show_sender", "0" if show_sender_on() else "1")
            t, k = settings_view(uid)
            edit(uid, mid, t, k)
            note = "✅ تم التفعيل" if show_sender_on() else "❌ تم التعطيل"
    elif data == "unbanall":
        n = qone("SELECT COUNT(*) FROM bans WHERE owner=?", (uid,))[0]
        run("DELETE FROM bans WHERE owner=?", (uid,))
        t, k = settings_view(uid)
        edit(uid, mid, t, k)
        note = "🔓 تم رفع الحظر عن " + str(n)
    elif data.startswith("ban:") or data.startswith("unb:"):
        target = int(data.split(":", 1)[1])
        if data.startswith("ban:"):
            run("INSERT OR IGNORE INTO bans(owner,target) VALUES(?,?)", (uid, target))
            run("DELETE FROM sess WHERE uid=? AND owner=?", (target, uid))
            note = "🚫 تم حظر المرسل"
            nk = [[{"text": "🔓 رفع الحظر", "callback_data": "unb:" + str(target)}]]
        else:
            run("DELETE FROM bans WHERE owner=? AND target=?", (uid, target))
            note = "✅ تم رفع الحظر"
            nk = [[{"text": "🚫 حظر المرسل", "callback_data": "ban:" + str(target)}]]
        api("editMessageReplyMarkup", chat_id=uid, message_id=mid, reply_markup={"inline_keyboard": nk})
    api("answerCallbackQuery", callback_query_id=c["id"], text=note or None)


def handle(u):
    try:
        if "message" in u:
            uid = (u["message"].get("from") or {}).get("id", 0)
            with user_lock(uid):
                on_message(u["message"])
        elif "callback_query" in u:
            uid = u["callback_query"]["from"]["id"]
            with user_lock(uid):
                on_callback(u["callback_query"])
    except Exception as e:
        print("error:", repr(e), flush=True)


def health_server():
    port = os.environ.get("PORT")
    if not port:
        return
    from http.server import BaseHTTPRequestHandler, HTTPServer

    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.end_headers()
            self.wfile.write(b"ok")

        def log_message(self, *a):
            return

    srv = HTTPServer(("0.0.0.0", int(port)), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()


def main():
    global BOT_USERNAME
    print("db: " + DB_PATH, flush=True)
    setup()
    run("DELETE FROM mapm WHERE ts < ?", (int(time.time()) - 180 * 86400,))
    health_server()
    while True:
        me = api("getMe")
        if me.get("ok"):
            BOT_USERNAME = me["result"]["username"]
            break
        print("getMe failed:", me.get("description"), flush=True)
        time.sleep(5)
    api("deleteWebhook")
    api("setMyCommands", commands=[
        {"command": "start", "description": "القائمة الرئيسية"},
        {"command": "link", "description": "إنشاء رابط صراحة خاص بك"},
        {"command": "exit", "description": "الخروج من الرابط"},
        {"command": "ban", "description": "حظر المرسل - بالرد"},
        {"command": "unban", "description": "رفع الحظر - بالرد"},
        {"command": "unbanall", "description": "رفع الحظر عن الجميع"},
        {"command": "report", "description": "إبلاغ عن محتوى مخالف"},
        {"command": "settings", "description": "الإعدادات"},
        {"command": "help", "description": "أوامر البوت"},
        {"command": "privacy", "description": "سياسة الخصوصية"},
        {"command": "termsofuse", "description": "شروط الإستخدام"},
    ])
    print("running as @" + BOT_USERNAME, flush=True)
    pool = ThreadPoolExecutor(max_workers=8)
    offset = int(cfg_get("offset", "0") or 0)
    while True:
        r = api("getUpdates", offset=offset, timeout=50, allowed_updates=["message", "callback_query"])
        if not r.get("ok"):
            if r.get("error_code") == 409:
                print("conflict: نسخة أخرى من البوت تعمل الآن", flush=True)
            time.sleep(3)
            continue
        ups = r.get("result") or []
        if not ups:
            continue
        for u in ups:
            offset = u["update_id"] + 1
            pool.submit(handle, u)
        cfg_set("offset", offset)


if __name__ == "__main__":
    main()
