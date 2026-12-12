"""Offline student registration: RetinaFace detect+align -> ArcFace embedding -> SQLite.

Usage:
  python register_students.py photos/              # Name.jpg, Name_1.jpg ... or photos/Name/*.jpg
  python register_students.py --webcam "Kishor"    # capture 5 samples (SPACE), Q quits
  python register_students.py --list
  python register_students.py --delete "Kishor"
"""
import argparse
import os
import sys

import cv2
import numpy as np
from deepface import DeepFace
from retinaface import RetinaFace

from common import add_embedding, connect, l2

IMG_EXT = (".jpg", ".jpeg", ".png", ".bmp", ".webp")
SAMPLES = 5


def embed_aligned(face_rgb):
    bgr = cv2.cvtColor(np.ascontiguousarray(face_rgb), cv2.COLOR_RGB2BGR)
    r = DeepFace.represent(img_path=bgr, model_name="ArcFace",
                           detector_backend="skip", enforce_detection=False, align=False)
    return l2(r[0]["embedding"])


def face_embedding(bgr):
    """Largest RetinaFace-aligned face in a BGR image -> embedding, or None."""
    faces = RetinaFace.extract_faces(img_path=bgr, align=True)
    if not faces:
        return None
    if len(faces) > 1:
        print(f"  {len(faces)} faces found, using the largest")
    best = max(faces, key=lambda f: f.shape[0] * f.shape[1])
    return embed_aligned(best)


def import_folder(folder):
    c, added = connect(), 0
    for root, _, files in os.walk(folder):
        for fn in sorted(files):
            if not fn.lower().endswith(IMG_EXT):
                continue
            path = os.path.join(root, fn)
            if os.path.abspath(root) != os.path.abspath(folder):
                name = os.path.basename(root)                      # photos/Name/x.jpg
            else:
                name = os.path.splitext(fn)[0].split("_")[0]       # Name_1.jpg
            img = cv2.imread(path)
            if img is None:
                print(f"Skipped {path}: unreadable")
                continue
            emb = face_embedding(img)
            if emb is None:
                print(f"Skipped {path}: no face found")
                continue
            add_embedding(c, name, emb)
            added += 1
            print(f"Added {name} ({fn})")
    print(f"Done: {added} embeddings")


def webcam(name):
    import platform
    cap = (cv2.VideoCapture(0, cv2.CAP_DSHOW) if platform.system() == "Windows"
           else cv2.VideoCapture(0))
    if not cap.isOpened():
        sys.exit("Cannot open camera")
    c, n = connect(), 0
    print(f"Registering '{name}': SPACE = capture ({SAMPLES}), vary angles; Q = quit")
    win = "Register"
    cv2.namedWindow(win)
    cv2.setWindowProperty(win, cv2.WND_PROP_TOPMOST, 1)
    while n < SAMPLES:
        ok, frame = cap.read()
        if not ok:
            break
        shown = frame.copy()
        cv2.putText(shown, f"{name}: {n}/{SAMPLES}", (10, 30),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 255, 0), 2)
        cv2.imshow(win, shown)
        key = cv2.waitKey(1) & 0xFF
        if key in (ord("q"), ord("Q")):
            break
        if key == 32:
            emb = face_embedding(frame)
            if emb is None:
                print("No face found, try again")
                continue
            add_embedding(c, name, emb)
            n += 1
    cap.release()
    cv2.destroyAllWindows()
    print(f"Saved {n} samples for {name}")


def list_users():
    c = connect()
    for name, k in c.execute(
            "SELECT u.name, COUNT(f.id) FROM users u LEFT JOIN faces f ON f.user_id=u.id "
            "GROUP BY u.id ORDER BY u.name"):
        print(f"{name:<25}{k} embeddings")


def delete_user(name):
    c = connect()
    cur = c.execute("DELETE FROM users WHERE name=?", (name,))
    c.commit()
    print("Deleted" if cur.rowcount else "No such user")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("folder", nargs="?")
    p.add_argument("--webcam", metavar="NAME")
    p.add_argument("--list", action="store_true")
    p.add_argument("--delete", metavar="NAME")
    a = p.parse_args()
    if a.webcam:
        webcam(a.webcam)
    elif a.list:
        list_users()
    elif a.delete:
        delete_user(a.delete)
    elif a.folder:
        import_folder(a.folder)
    else:
        print(__doc__)
