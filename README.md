# Parkwise — Intelligent Parking Assistant

A complete local Python computer-vision prototype that estimates parking-space occupancy, recommends the nearest suitable unoccupied space, manages reservations, and records activity in a browser dashboard.

## 1. Run it on your Mac (or Windows/Linux)

Requirements: Python 3.10 or later, a web browser and an internet connection only for installing the two Python packages. The demo does not need a camera, API key, cloud account or internet after installation.

1. Extract the ZIP and open the `Intelligent-Parking-Assistant` folder in VS Code.
2. Open Terminal > New Terminal.
3. Run these commands from the project folder:

**macOS / Linux**

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python app.py
```

**Windows PowerShell**

```powershell
py -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe app.py
```

Visit **http://localhost:8000**. Keep the terminal running; press Ctrl+C to stop it. If port 8000 is busy, run `python app.py --port 8001` and visit http://localhost:8001.

## 2. Try the working offline demo

The demo starts with 14 configured spaces, 7 occupied and 7 available. The camera image is synthetic, generated locally by Python; the vision algorithm really analyzes that image instead of reading the ground-truth occupancy labels.

- **Overview:** see occupied, available and reserved counts, labeled space overlays, recent activity and occupancy history.
- **Simulate arrival / departure:** create a new synthetic image with one randomly toggled space. Or select a space and simulate that exact space.
- **Find a parking space:** choose a standard, accessible or EV space. The assistant recommends the closest available space using its configured distance from the entrance.
- **Reserve:** hold a space for 10 minutes. A unique code appears. Reserved and borderline spaces are not recommended. A detected arrival in a reserved space consumes the reservation. Reservation expiry is processed on API activity and reflected by automatic dashboard refresh.
- **Space details:** click a space to inspect its status, type, distance, change score and reservation.
- **Activity history:** filter events and export the full log to CSV. Reset the synthetic scene from this page when desired.

## 3. Use actual camera images

This is a **fixed-camera snapshot** system, not a continuous CCTV stream. Use the same resolution/aspect ratio, angle and framing for all captures.

1. Capture a clear picture of the parking lot with all target spaces empty.
2. Open Camera setup and upload that reference.
3. Drag a rectangle tightly around the interior of each parking space. Keep rectangles distinct and avoid overlapping lanes. Edit the ID, type and measured entrance distance for each space.
4. Keep the initial threshold at 22% and save. The saved reference represents the empty scene. Recalibration replaces camera spaces and reservations; event history remains.
5. In the Camera lot overview, choose Scan camera image and upload a later image from the same fixed camera.
6. Test known empty and occupied spaces. Adjust the threshold by recalibrating if necessary. A lower threshold is more sensitive to change. Confirm borderline results manually.
7. Repeat scans whenever you want to update occupancy.

The `examples/` directory includes a matching synthetic empty reference and occupied frame for testing this workflow. To test without external data, upload `examples/empty.jpg`, draw at least one rectangle over A02 (the second space in the top row), save, then upload `examples/occupied.jpg`. The selected space should be occupied. You can also load the demo reference from Camera setup.

## 4. Technology stack

| Layer | Technology |
|---|---|
| Backend / HTTP API | Python standard library HTTP server |
| Computer vision | NumPy, Pillow |
| Database | SQLite |
| Frontend | HTML, CSS, vanilla JavaScript |
| Testing | Python unittest, real HTTP API requests |
| Sample scenes | Procedurally generated synthetic images |

The core processing is a classical computer-vision algorithm, not a trained deep-learning model. No external AI service is required.

## 5. Architecture

```text
Empty reference + configured rectangles       New camera snapshot
                  |                                    |
                  +----------- image comparison -------+
                                       |
                         Per-space change score
                                       |
                          Occupancy classification
                                       |
                      +----------------+---------------+
                      |                                |
              SQLite state & events          Recommendation logic
                      |                                |
                      +----------- HTTP API -----------+
                                       |
                          Browser parking dashboard
```

### Vision algorithm

1. Load and resize the empty reference and latest frame to the same dimensions.
2. Calculate the per-pixel RGB difference. Subtract a clipped median global brightness/color shift to reduce simple lighting changes.
3. Extract each configured region of interest, ignoring a small painted-border margin.
4. Measure the fraction of pixels whose mean absolute RGB residual exceeds 16 intensity levels (0–255).
5. Mark a space occupied when this fraction is at least the configured threshold. Scores within 3.5 percentage points of that threshold are uncertain; low-score uncertain spaces are labeled Review and not recommended. High-score uncertain spaces stay Occupied conservatively.
6. Record status changes and each scan in SQLite. The score is a measured change fraction, **not a calibrated probability or confidence percentage**.

### Recommendation algorithm

Filter spaces by the selected type, exclude occupied/reserved/review spaces, sort eligible spaces by entrance distance and ID, then choose the nearest. The server uses SQLite transactions to avoid double-booking under concurrent requests.

### Database

- `lots`: lot configuration, reference and latest image, threshold.
- `state`: latest observed status of each space.
- `reservations`: unique lot/space entry, code and expiry.
- `events`: calibration, arrival/departure and reservation changes.
- `samples`: scan-level occupancy totals.

A database is created automatically at `data/parking.sqlite3`. It persists across restarts. Use `--db path/to/database.sqlite3` to select another database. Live camera reference/latest frames are stored in that local database; do not share it without considering image privacy.

## 6. Verify

```bash
python -m unittest discover -s tests -v
python evaluate.py
```

The automated suite covers empty/occupied classification, all single-vehicle synthetic scenarios, brightness changes, invalid inputs, state persistence, arrival/departure, matching recommendations, concurrent reservation conflict handling, expiry, release, calibration/scan, and real HTTP API endpoints.

The evaluation generates random synthetic parking patterns with known labels. Its reported metrics are **synthetic-only** and cannot establish real-world performance. For real validation, collect labeled photos from your own fixed camera under different times/weather and compare predictions with manual labels.

## 7. Project files

```text
Intelligent-Parking-Assistant/
├── app.py                  Local HTTP server and API
├── requirements.txt        Python dependencies
├── evaluate.py             Synthetic evaluation script
├── README.md               Setup / technical guide
├── parking/
│   ├── __init__.py
│   ├── demo.py             Deterministic synthetic parking images
│   ├── vision.py           Image decoding and occupancy detection
│   └── store.py            SQLite, recommendations and reservations
├── static/
│   ├── index.html          Dashboard, calibration, activity pages
│   ├── style.css           Responsive interface
│   └── app.js              UI logic and API integration
├── examples/               Sample reference, frame and space metadata
├── docs/                   API and verification notes
└── tests/test_parking.py   Automated test suite
```

## 8. Scope and limitations

The project is a local single-operator prototype. It has no public deployment, user accounts, payment, license-plate recognition, or continuous live-video capture. It does not guarantee a space is physically empty and does not control barriers. The reservation is a local software hold, not enforcement. Shadows, rain, glare, moved cameras, pedestrians, low-contrast vehicles and other visual changes can produce inaccurate readings. Use manual checking for real parking decisions. A trained vehicle detector, streaming camera adapter, authentication, TLS, monitoring, privacy safeguards and independent real-world testing would be appropriate next steps before a production deployment.

## 9. Resume / demo explanation

“Built an intelligent parking assistant using Python, NumPy, Pillow and SQLite. Implemented calibrated computer vision to estimate parking occupancy, distance-based space recommendation, transactional reservations, an interactive parking dashboard, and automated tests.”

Explain that the computer vision is reference-image differencing, not YOLO or a trained neural network; the initial dataset is synthetic.
