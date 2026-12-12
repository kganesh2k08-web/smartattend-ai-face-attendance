# SmartAttend AI — Face Attendance System

Real-time GPU-accelerated face attendance system built with YOLOv8n-face, ByteTrack, RetinaFace, YuNet, ArcFace (512-D embeddings), SQLite, and a local Flask web interface (plus a Streamlit dashboard backup).

## Pipeline
1. **Enrollment (`register_students.py`)**: Detects and aligns faces with RetinaFace and stores L2-normalized 512-D ArcFace embeddings in `attendance.db`.
2. **Live Attendance (`face_attendance.py`)**: Enhances low-light frames (LAB CLAHE), tracks faces with YOLOv8n (`best.pt`) + ByteTrack, gates/aligns crops with YuNet, matches 512-D ArcFace embeddings by cosine similarity, and logs `Present` or `Late` once per person per day.
3. **Web App (`web_app.py`)**: Local Flask app (`127.0.0.1:5000`) with Home, Live Attendance, Face Registration, and Filterable Reports + CSV export.
4. **Backup Dashboard (`dashboard.py`)**: Streamlit UI with camera controls, metrics, filters, and CSV export.

## Setup (Windows / Python 3.11 + CUDA)
```powershell
py -3.11 -m venv .venv
.venv\Scripts\python.exe -m pip install --upgrade pip
.venv\Scripts\python.exe -m pip install torch==2.5.1 torchvision==0.20.1 --index-url https://download.pytorch.org/whl/cu121
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m pip uninstall -y opencv-python opencv-python-headless opencv-contrib-python opencv-contrib-python-headless
.venv\Scripts\python.exe -m pip install opencv-contrib-python==4.11.0.86
```

## Run
- **Web App**: Run `website.bat` (opens `http://127.0.0.1:5000`).
- **Streamlit Dashboard (backup)**: Run `dashboard.bat` (do not run at the same time as `website.bat`).
- **CLI Shortcuts**: `register.bat`, `run.bat`, `report.bat`.
- **Smoke Test**: Set `PYTHONUTF8=1` and run `.venv\Scripts\python.exe smoke_test.py`.
