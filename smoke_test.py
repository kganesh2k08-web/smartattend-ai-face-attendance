import os
from pathlib import Path

import cv2
import torch
from ultralytics import YOLO
from ultralytics.utils import ASSETS

import face_attendance
import register_students


def main():
    db_existed_before = os.path.exists("attendance.db")

    # 1. CUDA check
    cuda_ok = torch.cuda.is_available()
    print(f"[1] torch.cuda.is_available(): {cuda_ok} ({torch.__version__})")
    assert cuda_ok, "Expected torch.cuda.is_available() to be True"

    # 2. OpenCV GUI + YuNet check
    has_imshow = hasattr(cv2, "imshow")
    has_yunet = hasattr(cv2, "FaceDetectorYN")
    print(f"[2] cv2 {cv2.__version__}: imshow={has_imshow}, FaceDetectorYN={has_yunet}")
    assert has_imshow and has_yunet, "cv2 missing imshow or FaceDetectorYN"

    # Load test image
    img_path = Path(ASSETS) / "zidane.jpg"
    img = cv2.imread(str(img_path))
    assert img is not None, f"Could not read {img_path}"

    # 3. best.pt detects at least 1 face
    model = YOLO("best.pt")
    det = model.predict(img, conf=face_attendance.DET_CONF, imgsz=face_attendance.IMGSZ, verbose=False)[0]
    n_det = 0 if det.boxes is None else len(det.boxes)
    print(f"[3] best.pt predict on zidane.jpg: {n_det} face(s) detected")
    assert n_det >= 1, "Expected best.pt to detect at least 1 face"

    # 4. model.track works with tracker="bytetrack.yaml"
    trk = model.track(
        img,
        persist=True,
        tracker="bytetrack.yaml",
        imgsz=face_attendance.IMGSZ,
        conf=face_attendance.DET_CONF,
        verbose=False,
    )[0]
    boxes = [] if trk.boxes is None else trk.boxes.xyxy.int().cpu().tolist()
    has_ids = trk.boxes is not None and trk.boxes.id is not None
    print(f"[4] model.track bytetrack.yaml: {len(boxes)} box(es), track_ids={has_ids}")
    assert len(boxes) >= 1 and has_ids, "Expected model.track with bytetrack.yaml to return tracked boxes"

    # 5. register_students.face_embedding returns 512 values
    reg_emb = register_students.face_embedding(img)
    reg_len = 0 if reg_emb is None else len(reg_emb)
    print(f"[5] register_students.face_embedding dim: {reg_len}")
    assert reg_emb is not None and reg_len == 512, f"Expected 512-D embedding, got {reg_len}"

    # 6. face_attendance.embed_crop returns 512 values for at least one detected box
    crop_embs = [face_attendance.embed_crop(img, box) for box in boxes]
    valid_crops = [e for e in crop_embs if e is not None and len(e) == 512]
    print(f"[6] face_attendance.embed_crop valid 512-D embeddings: {len(valid_crops)}/{len(boxes)}")
    assert len(valid_crops) >= 1, "Expected at least one 512-D embedding from embed_crop"

    # Confirm no attendance.db was created/written
    db_exists_after = os.path.exists("attendance.db")
    assert db_existed_before == db_exists_after, "smoke_test unexpectedly created attendance.db"
    print("SMOKE TEST PASSED")


if __name__ == "__main__":
    main()
