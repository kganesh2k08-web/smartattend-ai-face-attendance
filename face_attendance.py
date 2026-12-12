"""Live attendance: YOLOv8n face detector + ByteTrack + YuNet gate/align + ArcFace + cosine.

Pipeline per frame:
  CLAHE (low light) -> YOLO track (ByteTrack ids) -> for each not-yet-confirmed track,
  every RECOG_EVERY frames: padded crop -> DeepFace(yunet align/gate, ArcFace 512-D)
  -> cosine match vs DB -> CONFIRM_HITS consistent matches -> mark attendance.

Usage:
  python face_attendance.py run [best.pt]
  python face_attendance.py report
  python face_attendance.py export out.csv
"""
import csv
import os
import platform
import sys
from datetime import datetime

import cv2
import numpy as np
from deepface import DeepFace
from ultralytics import YOLO

from common import connect, l2, load_known, mark, marked_today

MODEL_PATH = "best.pt"
CAM_INDEX = 0
IMGSZ = 416
DET_CONF = 0.4
SIM_THRESHOLD = 0.45   # cosine similarity; raise = stricter (0.35-0.6 typical)
GATE_CONF = 0.7        # min YuNet confidence, rejects non-face YOLO boxes
CONFIRM_HITS = 3       # consistent matches on one track before marking
RECOG_EVERY = 5        # frames between recognition attempts per track
MAX_TRIES = 30         # attempts before a track is labelled Unknown
PAD = 0.2              # crop padding around YOLO box
MIN_FACE = 48          # px, ignore tiny boxes
LOW_LIGHT_L = 90       # mean LAB-L below this triggers CLAHE


def open_camera():
    cap = (cv2.VideoCapture(CAM_INDEX, cv2.CAP_DSHOW) if platform.system() == "Windows"
           else cv2.VideoCapture(CAM_INDEX))
    if not cap.isOpened():
        sys.exit("Cannot open camera")
    return cap


def enhance(frame):
    """CLAHE on the L channel (LAB) when the frame is dark."""
    lab = cv2.cvtColor(frame, cv2.COLOR_BGR2LAB)
    l, a, b = cv2.split(lab)
    if l.mean() >= LOW_LIGHT_L:
        return frame
    l = cv2.createCLAHE(clipLimit=3.0, tileGridSize=(8, 8)).apply(l)
    return cv2.cvtColor(cv2.merge((l, a, b)), cv2.COLOR_LAB2BGR)


def embed_crop(img, box):
    """Padded crop -> YuNet gate+align -> ArcFace embedding. None if not a real face."""
    x1, y1, x2, y2 = box
    w, h = x2 - x1, y2 - y1
    if min(w, h) < MIN_FACE:
        return None
    px, py = int(w * PAD), int(h * PAD)
    H, W = img.shape[:2]
    crop = img[max(0, y1 - py):min(H, y2 + py), max(0, x1 - px):min(W, x2 + px)]
    if crop.size == 0:
        return None
    try:
        reps = DeepFace.represent(img_path=crop, model_name="ArcFace",
                                  detector_backend="yunet", align=True,
                                  enforce_detection=True)
    except ValueError:      # YuNet found no face -> reject box
        return None
    best = max(reps, key=lambda r: r.get("face_confidence", 0))
    if best.get("face_confidence", 0) < GATE_CONF:
        return None
    return l2(best["embedding"])


def match(emb, names, known):
    sims = known @ emb          # both L2-normalized -> cosine similarity
    i = int(np.argmax(sims))
    return (names[i], float(sims[i])) if sims[i] >= SIM_THRESHOLD else (None, float(sims[i]))


def run(model_path):
    if not os.path.exists(model_path):
        sys.exit(f"Model not found: {model_path}")
    c = connect()
    names, known = load_known(c)
    if len(known) == 0:
        sys.exit("No registered faces. Run register_students.py first.")
    model = YOLO(model_path)
    done = marked_today(c)
    tracks = {}   # track_id -> state
    cap = open_camera()
    print("Running. Q to quit.")
    win = "Attendance - Q to quit"
    cv2.namedWindow(win)
    cv2.setWindowProperty(win, cv2.WND_PROP_TOPMOST, 1)
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            work = enhance(frame)
            res = model.track(work, persist=True, tracker="bytetrack.yaml",
                              imgsz=IMGSZ, conf=DET_CONF, verbose=False)[0]
            if res.boxes is not None and res.boxes.id is not None:
                ids = res.boxes.id.int().cpu().tolist()
                boxes = res.boxes.xyxy.int().cpu().tolist()
            else:
                ids, boxes = [], []

            for tid, box in zip(ids, boxes):
                st = tracks.setdefault(tid, {"name": None, "cand": None, "hits": 0,
                                             "tries": 0, "n": 0})
                if st["name"] is None and st["tries"] < MAX_TRIES and st["n"] % RECOG_EVERY == 0:
                    st["tries"] += 1
                    emb = embed_crop(work, box)
                    if emb is not None:
                        who, _ = match(emb, names, known)
                        if who is None:
                            st["cand"], st["hits"] = None, 0
                        elif who == st["cand"]:
                            st["hits"] += 1
                        else:
                            st["cand"], st["hits"] = who, 1
                        if st["hits"] >= CONFIRM_HITS:
                            st["name"] = who
                            if who not in done:
                                mark(c, who)
                                done.add(who)
                st["n"] += 1

                if st["name"]:
                    label, color = f"{st['name']} (present)", (0, 255, 0)
                elif st["tries"] >= MAX_TRIES:
                    label, color = "Unknown", (0, 0, 255)
                else:
                    label, color = "verifying...", (0, 200, 255)
                x1, y1, x2, y2 = box
                cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
                cv2.putText(frame, f"#{tid} {label}", (x1, max(y1 - 8, 15)),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)
            cv2.imshow(win, frame)
            if cv2.waitKey(1) & 0xFF in (ord("q"), ord("Q")):
                break
    finally:
        cap.release()
        cv2.destroyAllWindows()


def report():
    c = connect()
    today = datetime.now().strftime("%Y-%m-%d")
    rows = c.execute(
        "SELECT u.name,a.time,a.status FROM attendance a JOIN users u ON u.id=a.user_id "
        "WHERE a.date=? ORDER BY a.time", (today,)).fetchall()
    print(f"Present today ({len(rows)}):")
    for r in rows:
        print(f"  {r[0]:<20}{r[1]}  {r[2]}")


def export(path):
    c = connect()
    rows = c.execute(
        "SELECT u.name,a.date,a.time,a.status FROM attendance a JOIN users u ON u.id=a.user_id "
        "ORDER BY a.date, a.time").fetchall()
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Name", "Date", "Time", "Status"])
        w.writerows(rows)
    print(f"Exported {len(rows)} rows to {path}")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    arg = sys.argv[2] if len(sys.argv) > 2 else None
    if cmd == "run":
        run(arg or MODEL_PATH)
    elif cmd == "report":
        report()
    elif cmd == "export" and arg:
        export(arg)
    else:
        print(__doc__)
