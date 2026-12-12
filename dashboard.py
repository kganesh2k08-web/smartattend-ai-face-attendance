"""Streamlit dashboard for attendance.db with live camera controls."""
import html
import os
import sqlite3
import subprocess
import sys
import threading
from datetime import date
from pathlib import Path

import pandas as pd
import streamlit as st

APP_DIR = Path(__file__).resolve().parent
DB_FILE = str(APP_DIR / "attendance.db")
LOG_FILE = APP_DIR / "camera.log"

st.set_page_config(page_title="Face Attendance", layout="wide")

st.markdown(
    """
    <style>
    .block-container {
        padding-top: 1.75rem;
        padding-bottom: 2rem;
        max-width: 1200px;
    }
    .fa-header {
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 1rem;
        flex-wrap: wrap;
        margin-bottom: 1.25rem;
    }
    .fa-title {
        margin: 0;
        font-size: 1.85rem;
        font-weight: 700;
        color: #E6EAF2;
        line-height: 1.2;
    }
    .fa-date {
        margin-top: 0.25rem;
        font-size: 0.92rem;
        color: #94A3B8;
    }
    .fa-pill {
        display: inline-flex;
        align-items: center;
        gap: 0.45rem;
        padding: 0.38rem 0.85rem;
        border-radius: 999px;
        font-size: 0.85rem;
        font-weight: 600;
        border: 1px solid rgba(255, 255, 255, 0.1);
        background: #141A26;
        color: #E6EAF2;
        white-space: nowrap;
    }
    .fa-dot {
        width: 8px;
        height: 8px;
        border-radius: 50%;
        display: inline-block;
    }
    .fa-pill-running {
        color: #4ADE80;
        border-color: rgba(34, 197, 94, 0.35);
        background: rgba(34, 197, 94, 0.12);
    }
    .fa-pill-running .fa-dot { background: #22C55E; }
    .fa-pill-starting {
        color: #93C5FD;
        border-color: rgba(79, 140, 255, 0.35);
        background: rgba(79, 140, 255, 0.12);
    }
    .fa-pill-starting .fa-dot { background: #4F8CFF; }
    .fa-pill-stopped {
        color: #CBD5E1;
        border-color: rgba(148, 163, 184, 0.25);
        background: rgba(148, 163, 184, 0.1);
    }
    .fa-pill-stopped .fa-dot { background: #94A3B8; }
    .fa-pill-error {
        color: #FCA5A5;
        border-color: rgba(239, 68, 68, 0.35);
        background: rgba(239, 68, 68, 0.12);
    }
    .fa-pill-error .fa-dot { background: #EF4444; }

    .st-key-camera_card,
    .st-key-register_card,
    .st-key-filters_row,
    .st-key-empty_state {
        background: #141A26;
        border: 1px solid rgba(255, 255, 255, 0.08);
        border-radius: 12px;
        padding: 1.1rem 1.25rem;
        box-shadow: none;
    }
    .fa-card-title {
        font-size: 1rem;
        font-weight: 600;
        color: #E6EAF2;
        margin: 0 0 0.2rem 0;
    }
    .fa-helper {
        font-size: 0.83rem;
        color: #94A3B8;
        margin: 0 0 0.85rem 0;
    }
    .st-key-start_btn button {
        background-color: #4F8CFF;
        color: #FFFFFF;
        border: 1px solid #4F8CFF;
        border-radius: 10px;
        font-weight: 600;
        min-height: 2.65rem;
    }
    .st-key-start_btn button:disabled {
        opacity: 0.45;
    }
    .st-key-stop_btn button {
        background-color: transparent;
        color: #F87171;
        border: 1.5px solid #EF4444;
        border-radius: 10px;
        font-weight: 600;
        min-height: 2.65rem;
    }
    .st-key-stop_btn button:hover:not(:disabled) {
        background-color: rgba(239, 68, 68, 0.12);
        border-color: #F87171;
        color: #FCA5A5;
    }
    .st-key-stop_btn button:disabled {
        border-color: rgba(239, 68, 68, 0.3);
        color: rgba(248, 113, 113, 0.4);
    }
    .st-key-reg_btn button {
        border-radius: 10px;
        font-weight: 600;
        min-height: 2.5rem;
    }

    .st-key-metric_blue,
    .st-key-metric_green,
    .st-key-metric_amber,
    .st-key-metric_red {
        background: #141A26;
        border: 1px solid rgba(255, 255, 255, 0.08);
        border-radius: 12px;
        padding: 0.9rem 1.1rem;
        box-shadow: none;
    }
    .st-key-metric_blue { border-top: 3px solid #4F8CFF; }
    .st-key-metric_green { border-top: 3px solid #22C55E; }
    .st-key-metric_amber { border-top: 3px solid #F59E0B; }
    .st-key-metric_red { border-top: 3px solid #EF4444; }

    .st-key-filters_row {
        margin-top: 0.75rem;
        margin-bottom: 0.75rem;
    }
    .st-key-empty_state {
        text-align: center;
        color: #94A3B8;
        padding: 1.5rem 1.25rem;
        margin-top: 0.5rem;
    }

    @media (max-width: 768px) {
        .block-container {
            padding-top: 1rem;
            padding-left: 1rem;
            padding-right: 1rem;
        }
        .st-key-camera_card,
        .st-key-register_card {
            margin-bottom: 0.75rem;
        }
        .st-key-metric_blue,
        .st-key-metric_green,
        .st-key-metric_amber,
        .st-key-metric_red {
            margin-bottom: 0.5rem;
        }
    }
    </style>
    """,
    unsafe_allow_html=True,
)


@st.cache_resource
def get_camera_state():
    return {
        "lock": threading.Lock(),
        "proc": None,
        "mode": None,
        "target": None,
        "status": "Stopped",
        "stopped_by_user": False,
        "last_rc": None,
        "log_fh": None,
    }


def _close_log(state):
    fh = state.get("log_fh")
    if fh is not None:
        try:
            fh.close()
        except OSError:
            pass
        state["log_fh"] = None


def _read_log_tail(max_lines=25):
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
    state = get_camera_state()
    with state["lock"]:
        proc = state["proc"]
        if proc is not None:
            rc = proc.poll()
            if rc is None:
                state["status"] = "Running" if _is_camera_ready(state["mode"]) else "Starting"
            else:
                _close_log(state)
                state["proc"] = None
                state["last_rc"] = rc
                if state["stopped_by_user"] or rc == 0:
                    state["status"] = "Stopped"
                else:
                    state["status"] = "Error"
        return {
            "running": state["proc"] is not None,
            "mode": state["mode"],
            "target": state["target"],
            "status": state["status"],
            "last_rc": state["last_rc"],
        }


def start_camera(mode, args, target=None):
    state = get_camera_state()
    with state["lock"]:
        proc = state["proc"]
        if proc is not None and proc.poll() is None:
            return False
        _close_log(state)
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
        state.update({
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
    state = get_camera_state()
    with state["lock"]:
        proc = state["proc"]
        state["stopped_by_user"] = True
        if proc is not None and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=2)
        _close_log(state)
        state["proc"] = None
        state["status"] = "Stopped"
        state["last_rc"] = 0


@st.cache_data(ttl=2)
def load():
    c = sqlite3.connect(DB_FILE)
    try:
        users = pd.read_sql("SELECT name FROM users ORDER BY name", c)
        att = pd.read_sql(
            "SELECT u.name AS Name, a.date AS Date, a.time AS Time, a.status AS Status "
            "FROM attendance a JOIN users u ON u.id=a.user_id ORDER BY a.date DESC, a.time",
            c)
    except Exception:
        users, att = pd.DataFrame({"name": []}), pd.DataFrame(
            columns=["Name", "Date", "Time", "Status"])
    finally:
        c.close()
    return users, att


def _status_pill_html(info):
    status = info["status"]
    pill_map = {
        "Running": ("fa-pill-running", "Running"),
        "Starting": ("fa-pill-starting", "Starting"),
        "Error": ("fa-pill-error", "Error"),
        "Stopped": ("fa-pill-stopped", "Stopped"),
    }
    cls, label = pill_map.get(status, ("fa-pill-stopped", "Stopped"))
    if status in ("Running", "Starting"):
        detail = (
            f"Registration ({html.escape(info['target'])})"
            if info["mode"] == "register" and info["target"]
            else "Face Recognition"
        )
        label = f"{label} · {detail}"
    return f'<span class="fa-pill {cls}"><span class="fa-dot"></span>{label}</span>'


def _style_status(val):
    if val == "Present":
        return "color: #22C55E; font-weight: 600;"
    if val == "Late":
        return "color: #F59E0B; font-weight: 600;"
    return ""


@st.fragment(run_every=5)
def header_fragment():
    info = sync_camera_state()
    today_label = date.today().strftime("%A, %d %B %Y")
    with st.container(key="app_header"):
        st.markdown(
            f"""
            <div class="fa-header">
                <div>
                    <h1 class="fa-title">Face Attendance</h1>
                    <div class="fa-date">{today_label}</div>
                </div>
                {_status_pill_html(info)}
            </div>
            """,
            unsafe_allow_html=True,
        )


header_fragment()

top_left, top_right = st.columns(2, gap="medium")

with top_left:
    with st.container(key="camera_card"):
        @st.fragment(run_every=5)
        def camera_controls_fragment():
            info = sync_camera_state()
            running = info["running"]
            status = info["status"]

            st.markdown(
                '<div class="fa-card-title">Camera Controls</div>'
                '<div class="fa-helper">Models take some seconds to load before the camera window opens.</div>',
                unsafe_allow_html=True,
            )

            b1, b2 = st.columns(2, gap="small")
            with b1:
                with st.container(key="start_btn"):
                    if st.button(
                        "Start Face Recognition",
                        type="primary",
                        use_container_width=True,
                        disabled=running,
                    ):
                        if start_camera("recognition", ["face_attendance.py", "run"]):
                            st.rerun()
            with b2:
                with st.container(key="stop_btn"):
                    if st.button(
                        "Stop Camera",
                        use_container_width=True,
                        disabled=not running,
                    ):
                        stop_camera()
                        st.rerun()

            if status == "Starting":
                st.info("Loading detection and recognition models...")
            elif status == "Error":
                st.error(f"Camera process exited with error code {info['last_rc']}.")
                tail = _read_log_tail()
                if tail:
                    st.code(tail, language="text")

        camera_controls_fragment()

with top_right:
    with st.container(key="register_card"):
        st.markdown(
            '<div class="fa-card-title">Register New Face</div>'
            '<div class="fa-helper">Click the camera window, press SPACE 5 times, Q to quit</div>',
            unsafe_allow_html=True,
        )
        st.text_input(
            "Name",
            key="register_name",
            placeholder="Enter person's name",
            label_visibility="collapsed",
        )

        @st.fragment(run_every=5)
        def register_button_fragment():
            info = sync_camera_state()
            running = info["running"]

            with st.container(key="reg_btn"):
                if st.button("Register New Face", use_container_width=True, disabled=running):
                    name = st.session_state.get("register_name", "").strip()
                    if not name:
                        st.warning("Please enter a name before registering.")
                    else:
                        if start_camera("register", ["register_students.py", "--webcam", name], target=name):
                            st.rerun()

        register_button_fragment()


@st.fragment(run_every=5)
def records_fragment():
    users, att = load()
    if users.empty:
        with st.container(key="empty_state"):
            st.markdown("No data yet. Register a face above and run face recognition to record attendance.")
        st.stop()

    att["Date"] = pd.to_datetime(att["Date"]).dt.date
    today = date.today()
    today_df = att[att["Date"] == today]
    registered = len(users)
    present_today = len(today_df)
    late_today = int((today_df["Status"] == "Late").sum())
    absent_today = registered - present_today

    m1, m2, m3, m4 = st.columns(4, gap="medium")
    with m1:
        with st.container(key="metric_blue"):
            st.metric("Registered", registered)
    with m2:
        with st.container(key="metric_green"):
            st.metric("Present today", present_today)
    with m3:
        with st.container(key="metric_amber"):
            st.metric("Late today", late_today)
    with m4:
        with st.container(key="metric_red"):
            st.metric("Absent today", absent_today)

    with st.container(key="filters_row"):
        f1, f2, f3 = st.columns([1, 1, 2], gap="medium")
        start = f1.date_input(
            "From",
            value=att["Date"].min() if not att.empty else date.today(),
            key="att_start",
        )
        end = f2.date_input("To", value=date.today(), key="att_end")
        name_filter = f3.multiselect(
            "Filter by name",
            sorted(users["name"]),
            key="att_names",
        )

    view = att[(att["Date"] >= start) & (att["Date"] <= end)]

    tab1, tab2, tab3 = st.tabs(["Records", "Absent today", "Summary"])

    with tab1:
        shown = view[view["Name"].isin(name_filter)] if name_filter else view
        if shown.empty:
            with st.container(key="empty_state"):
                st.markdown("No attendance records match the selected dates or name filter.")
        else:
            st.dataframe(
                shown.style.map(_style_status, subset=["Status"]),
                use_container_width=True,
                hide_index=True,
            )
        st.download_button("Download CSV", shown.to_csv(index=False), "attendance.csv", "text/csv")

    with tab2:
        absent = sorted(set(users["name"]) - set(today_df["Name"]))
        if not absent:
            with st.container(key="empty_state"):
                st.markdown("All registered people are present today.")
        else:
            st.caption(f"{len(absent)} absent today")
            st.dataframe(pd.DataFrame({"Name": absent}), use_container_width=True, hide_index=True)

    with tab3:
        if view.empty:
            with st.container(key="empty_state"):
                st.markdown("No records in the selected date range.")
        else:
            working_days = view["Date"].nunique()
            summary = view.groupby("Name").agg(
                Days_Present=("Date", "nunique"),
                Days_Late=("Status", lambda s: int((s == "Late").sum())),
            ).reset_index()
            summary["Attendance_%"] = (summary["Days_Present"] / working_days * 100).round(1)
            st.caption(f"Based on {working_days} day(s) with any attendance in range.")
            st.dataframe(summary, use_container_width=True, hide_index=True)
            st.bar_chart(summary.set_index("Name")["Days_Present"])


records_fragment()
