from flask import Flask, render_template, request, jsonify
from instagrapi import Client
from instagrapi.exceptions import ChallengeRequired, FeedbackRequired, PleaseWaitFewMinutes, LoginRequired
import threading
import time
import random
import os
import gc
import json

app = Flask(__name__)
app.secret_key = "sujal_hawk_spam_2026"

state = {
    "running": False,
    "sent": 0,
    "logs": [],
    "start_time": None,
    "current_acc_index": 0,
    "account_stats": []
}

cfg = {
    "accounts": [],  # {"sessionid": "...", "thread_id": 123456789012345, "proxy": "http://..." (optional)}
    "messages": [],
    "spam_delay": 30,          # user se form mein set hoga
    "break_sec": 120,
    "switch_after_msgs": 100
}

# Device rotation
DEVICES = [
    {"phone_manufacturer": "Google", "phone_model": "Pixel 9 Pro", "android_version": 35, "android_release": "15", "app_version": "330.0.0.45.112"},
    {"phone_manufacturer": "Samsung", "phone_model": "SM-S938B", "android_version": 35, "android_release": "15", "app_version": "331.0.0.38.120"},
    {"phone_manufacturer": "OnePlus", "phone_model": "CPH2653", "android_version": 35, "android_release": "15", "app_version": "329.0.0.55.99"},
    {"phone_manufacturer": "Xiaomi", "phone_model": "24053PY3BC", "android_version": 35, "android_release": "15", "app_version": "332.0.0.29.110"},
]

def log(msg, important=False):
    entry = f"[{time.strftime('%H:%M:%S')}] {msg}"
    if important:
        entry = f"★★★ {entry} ★★★"
    state["logs"].append(entry)
    print(entry)  # Render logs mein dikhega
    if len(state["logs"]) > 800:
        state["logs"] = state["logs"][-800:]
    gc.collect()

def save_session(cl, index):
    try:
        settings = cl.get_settings()
        with open(f"sessions/acc_{index}.json", "w") as f:
            json.dump(settings, f)
        log(f"Session saved for account #{index+1}")
    except Exception as e:
        log(f"Session save failed for acc #{index+1}: {str(e)}")

def load_session(cl, index):
    path = f"sessions/acc_{index}.json"
    if os.path.exists(path):
        try:
            with open(path, "r") as f:
                settings = json.load(f)
            cl.set_settings(settings)
            log(f"Loaded saved session for account #{index+1}")
            return True
        except Exception as e:
            log(f"Session load failed for acc #{index+1}: {str(e)}")
    return False

def get_client(index):
    acc = cfg["accounts"][index]
    cl = Client()
    cl.delay_range = [5, 15]

    if "proxy" in acc and acc["proxy"]:
        cl.set_proxy(acc["proxy"])
        log(f"Using proxy for acc #{index+1}: {acc['proxy']}")

    device = random.choice(DEVICES)
    cl.set_device(device)
    cl.set_user_agent(f"Instagram {device['app_version']} Android ({device['android_version']}/{device['android_release']}; 480dpi; 1080x2400; {device['phone_manufacturer']}; {device['phone_model']}; raven; raven; en_US)")

    # Try load saved session first
    if load_session(cl, index):
        return cl

    try:
        cl.login_by_sessionid(acc["sessionid"])
        log(f"LOGIN SUCCESS ACCOUNT #{index+1} (Device: {device['phone_model']})")
        save_session(cl, index)  # save for next time
        return cl
    except LoginRequired:
        log(f"ACCOUNT #{index+1} SESSION EXPIRED")
    except Exception as e:
        log(f"ACCOUNT #{index+1} LOGIN FAILED → {str(e)[:100]}")
    return None

def switch_account():
    state["current_acc_index"] = (state["current_acc_index"] + 1) % len(cfg["accounts"])
    log(f"SWITCHED TO ACCOUNT #{state['current_acc_index']+1}")

def combo_loop():
    state["account_stats"] = [{"sent": 0, "errors": 0} for _ in cfg["accounts"]]

    current_cl = get_client(state["current_acc_index"])
    if not current_cl:
        log("NO WORKING ACCOUNT — STOPPING")
        state["running"] = False
        return

    sent_this_account = 0
    total_sent = 0

    while state["running"]:
        try:
            msg = random.choice(cfg["messages"])
            # Minimal variation rakha (sirf emoji optional)
            if random.random() > 0.6:
                msg += " " + random.choice(['🔥', '💀', '😈', '🚀', '😂'])

            thread_id = str(cfg["accounts"][state["current_acc_index"]]["thread_id"])
            if current_cl.direct_send(msg, thread_ids=[thread_id]):
                state["sent"] += 1
                state["account_stats"][state["current_acc_index"]]["sent"] += 1
                sent_this_account += 1
                total_sent += 1
                log(f"SENT #{state['sent']} → {msg[:40]} (Acc #{state['current_acc_index']+1})")

            # Switch account
            if total_sent >= cfg["switch_after_msgs"]:
                switch_account()
                current_cl = get_client(state["current_acc_index"])
                if not current_cl:
                    state["running"] = False
                    break
                total_sent = 0

            # User set delay (fixed + chhota jitter for safety)
            delay = cfg["spam_delay"] + random.uniform(-2, 3)
            time.sleep(max(5, delay))  # min 5 sec safety

            # Break after many messages (optional safety)
            if sent_this_account >= 50:
                log(f"BREAK {cfg['break_sec']} sec")
                time.sleep(cfg["break_sec"])
                sent_this_account = 0

        except (ChallengeRequired, FeedbackRequired):
            log("Challenge/Feedback → skipping 60s")
            time.sleep(60)
        except PleaseWaitFewMinutes:
            log("Rate limit → waiting 10 min")
            time.sleep(600)
        except Exception as e:
            log(f"ACTION FAILED → {str(e)[:80]}")
            time.sleep(20)
            switch_account()
            current_cl = get_client(state["current_acc_index"])
            if not current_cl:
                state["running"] = False
                break

@app.route("/")
def index():
    return render_template("index.html")

@app.route("/start", methods=["POST"])
def start():
    global state, cfg
    state["running"] = False
    time.sleep(1)

    state = {
        "running": True,
        "sent": 0,
        "logs": ["[START] Initializing..."],
        "start_time": time.time(),
        "current_acc_index": 0,
        "account_stats": []
    }

    try:
        acc_lines = request.form.get("accounts", "").strip().splitlines()
        cfg["accounts"] = []
        for line in acc_lines:
            line = line.strip()
            if not line:
                continue
            parts = line.split(":")
            if len(parts) < 2:
                continue
            sessionid = parts[0].strip()
            thread_id = int(parts[1].strip())
            proxy = parts[2].strip() if len(parts) > 2 else None
            cfg["accounts"].append({"sessionid": sessionid, "thread_id": thread_id, "proxy": proxy})

        cfg["messages"] = [m.strip() for m in request.form.get("messages", "").splitlines() if m.strip()]
        cfg["spam_delay"] = float(request.form.get("spam_delay", 30))
        cfg["break_sec"] = int(request.form.get("break_sec", 120))
        cfg["switch_after_msgs"] = int(request.form.get("switch_after_msgs", 100))

        if not cfg["accounts"] or not cfg["messages"]:
            raise ValueError("Accounts ya messages missing")

        threading.Thread(target=combo_loop, daemon=True).start()
        log(f"[STARTED] {len(cfg['accounts'])} accounts | Delay: {cfg['spam_delay']} sec")

        return jsonify({"ok": True})

    except Exception as e:
        state["running"] = False
        log(f"[START ERROR] {str(e)}")
        return jsonify({"ok": False, "error": str(e)})

@app.route("/stop")
def stop():
    state["running"] = False
    log("[STOPPED] By user")
    return jsonify({"ok": True})

@app.route("/status")
def status():
    uptime = "00:00:00"
    if state.get("start_time"):
        t = int(time.time() - state["start_time"])
        h, r = divmod(t, 3600)
        m, s = divmod(r, 60)
        uptime = f"{h:02d}:{m:02d}:{s:02d}"
    return jsonify({
        "running": state["running"],
        "sent": state["sent"],
        "uptime": uptime,
        "logs": state["logs"][-150:]
    })

if __name__ == "__main__":
    # Sessions folder banao agar nahi hai
    os.makedirs("sessions", exist_ok=True)
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
