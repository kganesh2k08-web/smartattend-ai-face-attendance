"""Flask web application for SmartAttend AI (Face Attendance System)."""
import csv
import io
import os
import sqlite3
import subprocess
import sys
import threading
from datetime import date
from pathlib import Path

from flask import Flask, Response, abort, jsonify, render_template, request

APP_DIR = Path(__file__).resolve().parent
DB_FILE = str(APP_DIR / "attendance.db")
LOG_FILE = APP_DIR / "camera.log"
ACTION_HEADER = "X-SmartAttend-Action"

app = Flask(
    __name__,
    template_folder=str(APP_DIR / "templates"),
    static_folder=str(APP_DIR / "static"),
)

_cam_lock = threading.Lock()
_cam_state = {
    "proc": None,
    "mode": None,
    "target": None,
    "status": "Stopped",
    "stopped_by_user": False,
    "last_rc": None,
    "log_fh": None,
}


def _close_log():
    fh = _cam_state.get("log_fh")
    if fh is not None:
        try:
            fh.close()
        except OSError:
            pass
        _cam_state["log_fh"] = None


def _read_log_tail(max_lines=30):
    if not LOG_FILE.exists():
        return ""
    try:
        lines = LOG_FILE.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return ""
    return "\n".join(lines[-max_lines:])


def _is_camera_ready(mode):
    if not LOG_FILE.exists():
        return False
    try:
        text = LOG_FILE.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    marker = "Running. Q to quit." if mode == "recognition" else "Registering "
    return marker in text


def sync_camera_state():
    with _cam_lock:
        proc = _cam_state["proc"]
        if proc is not None:
            rc = proc.poll()
            if rc is None:
                _cam_state["status"] = (
                    "Running" if _is_camera_ready(_cam_state["mode"]) else "Starting"
                )
            else:
                _close_log()
                _cam_state["proc"] = None
                _cam_state["last_rc"] = rc
                if _cam_state["stopped_by_user"] or rc == 0:
                    _cam_state["status"] = "Stopped"
                else:
                    _cam_state["status"] = "Error"
        return {
            "running": _cam_state["proc"] is not None,
            "mode": _cam_state["mode"],
            "target": _cam_state["target"],
            "status": _cam_state["status"],
            "last_rc": _cam_state["last_rc"],
            "log_tail": _read_log_tail(),
        }


def start_camera(mode, args, target=None):
    with _cam_lock:
        proc = _cam_state["proc"]
        if proc is not None and proc.poll() is None:
            return False
        _close_log()
        log_fh = open(LOG_FILE, "w", encoding="utf-8", errors="replace")
        env = os.environ.copy()
        env["PYTHONUTF8"] = "1"
        env["PYTHONUNBUFFERED"] = "1"
        proc = subprocess.Popen(
            [sys.executable, *args],
            cwd=str(APP_DIR),
            env=env,
            stdout=log_fh,
            stderr=subprocess.STDOUT,
        )
        _cam_state.update({
            "proc": proc,
            "mode": mode,
            "target": target,
            "status": "Starting",
            "stopped_by_user": False,
            "last_rc": None,
            "log_fh": log_fh,
        })
        return True


def stop_camera():
    with _cam_lock:
        proc = _cam_state["proc"]
        _cam_state["stopped_by_user"] = True
        if proc is not None and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=2)
        _close_log()
        _cam_state["proc"] = None
        _cam_state["status"] = "Stopped"
        _cam_state["last_rc"] = 0


def load_db():
    """Load users and attendance records matching dashboard.py queries."""
    conn = sqlite3.connect(DB_FILE)
    try:
        users = [
            row[0]
            for row in conn.execute("SELECT name FROM users ORDER BY name").fetchall()
        ]
        att = [
            {"Name": r[0], "Date": r[1], "Time": r[2], "Status": r[3]}
            for r in conn.execute(
                "SELECT u.name, a.date, a.time, a.status "
                "FROM attendance a JOIN users u ON u.id = a.user_id "
                "ORDER BY a.date DESC, a.time"
            ).fetchall()
        ]
    except Exception:
        users, att = [], []
    finally:
        conn.close()
    return users, att


def compute_overview():
    users, att = load_db()
    today_str = date.today().strftime("%Y-%m-%d")
    today_records = [r for r in att if r["Date"] == today_str]
    registered = len(users)
    present_today = len(today_records)
    late_today = sum(1 for r in today_records if r["Status"] == "Late")
    absent_today = registered - present_today
    absent_names = sorted(set(users) - {r["Name"] for r in today_records})
    return {
        "has_data": bool(users),
        "today": today_str,
        "today_label": date.today().strftime("%A, %d %B %Y"),
        "registered": registered,
        "present_today": present_today,
        "late_today": late_today,
        "absent_today": absent_today,
        "today_records": today_records,
        "absent_names": absent_names,
        "users": users,
        "att": att,
    }


def compute_reports(start_arg=None, end_arg=None, selected_names=None):
    users, att = load_db()
    today_str = date.today().strftime("%Y-%m-%d")
    default_start = min((r["Date"] for r in att), default=today_str)
    default_end = today_str

    start = (start_arg or default_start).strip() or default_start
    end = (end_arg or default_end).strip() or default_end

    view = [r for r in att if start <= r["Date"] <= end]
    names_set = {n for n in (selected_names or []) if n}
    shown = [r for r in view if r["Name"] in names_set] if names_set else view

    working_days = len({r["Date"] for r in view})
    grouped = {}
    for r in view:
        entry = grouped.setdefault(r["Name"], {"dates": set(), "late": 0})
        entry["dates"].add(r["Date"])
        if r["Status"] == "Late":
            entry["late"] += 1

    summary = []
    if working_days > 0:
        for name in sorted(grouped):
            days_present = len(grouped[name]["dates"])
            days_late = grouped[name]["late"]
            pct = round(days_present / working_days * 100, 1)
            summary.append({
                "Name": name,
                "Days_Present": days_present,
                "Days_Late": days_late,
                "Attendance_Pct": pct,
            })

    return {
        "has_data": bool(users),
        "users": users,
        "start": start,
        "end": end,
        "default_start": default_start,
        "default_end": default_end,
        "shown": shown,
        "working_days": working_days,
        "summary": summary,
    }


def _require_action_header():
    if request.headers.get(ACTION_HEADER) != "1":
        abort(403, description="Missing required action header.")


@app.route("/")
def home_page():
    return render_template(
        "home.html",
        active_page="home",
        overview=compute_overview(),
        camera=sync_camera_state(),
    )


@app.route("/attendance")
def attendance_page():
    return render_template(
        "attendance.html",
        active_page="attendance",
        overview=compute_overview(),
        camera=sync_camera_state(),
    )


@app.route("/register")
def register_page():
    return render_template(
        "register.html",
        active_page="register",
        overview=compute_overview(),
        camera=sync_camera_state(),
    )


@app.route("/reports")
def reports_page():
    start = request.args.get("start")
    end = request.args.get("end")
    names = request.args.getlist("names")
    return render_template(
        "reports.html",
        active_page="reports",
        overview=compute_overview(),
        reports=compute_reports(start, end, names),
        selected_names=names,
        camera=sync_camera_state(),
    )


@app.route("/api/status")
def api_status():
    return jsonify({"camera": sync_camera_state()})


@app.route("/api/overview")
def api_overview():
    ov = compute_overview()
    return jsonify({
        "camera": sync_camera_state(),
        "has_data": ov["has_data"],
        "today": ov["today"],
        "today_label": ov["today_label"],
        "registered": ov["registered"],
        "present_today": ov["present_today"],
        "late_today": ov["late_today"],
        "absent_today": ov["absent_today"],
        "today_records": ov["today_records"],
        "absent_names": ov["absent_names"],
    })


@app.route("/api/reports")
def api_reports():
    start = request.args.get("start")
    end = request.args.get("end")
    names = request.args.getlist("names")
    rep = compute_reports(start, end, names)
    rep["camera"] = sync_camera_state()
    return jsonify(rep)


@app.route("/api/reports/export")
def api_reports_export():
    start = request.args.get("start")
    end = request.args.get("end")
    names = request.args.getlist("names")
    rep = compute_reports(start, end, names)

    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(["Name", "Date", "Time", "Status"])
    for r in rep["shown"]:
        writer.writerow([r["Name"], r["Date"], r["Time"], r["Status"]])

    return Response(
        buf.getvalue(),
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="attendance.csv"'},
    )


@app.route("/api/camera/start", methods=["POST"])
def api_camera_start():
    _require_action_header()
    started = start_camera("recognition", ["face_attendance.py", "run"])
    if not started:
        return jsonify({"ok": False, "error": "Camera is already running.", "camera": sync_camera_state()}), 409
    return jsonify({"ok": True, "camera": sync_camera_state()})


@app.route("/api/camera/stop", methods=["POST"])
def api_camera_stop():
    _require_action_header()
    stop_camera()
    return jsonify({"ok": True, "camera": sync_camera_state()})


@app.route("/api/camera/register", methods=["POST"])
def api_camera_register():
    _require_action_header()
    payload = request.get_json(silent=True) or {}
    name = str(payload.get("name", "")).strip()
    if not name:
        return jsonify({"ok": False, "error": "Please enter a non-empty name.", "camera": sync_camera_state()}), 400
    started = start_camera("register", ["register_students.py", "--webcam", name], target=name)
    if not started:
        return jsonify({"ok": False, "error": "Camera is already running.", "camera": sync_camera_state()}), 409
    return jsonify({"ok": True, "camera": sync_camera_state()})


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False, threaded=True)
