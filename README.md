# 🌊 SAR Flood Mapping Tool

Satellite-based flood detection using **Sentinel-1 SAR** imagery and **Google Earth Engine**.
Draw an area of interest, pick your date ranges, and get flood extent, affected cropland,
urban areas, and exposed population — all visualized on an interactive map.

## Project Structure

```
├── backend/
│   ├── app.py               # Flask API server
│   ├── flood_analysis.py    # GEE flood detection pipeline (Python)
│   └── __init__.py
├── frontend/
│   ├── index.html           # Main UI
│   ├── style.css            # Styles
│   └── app.js               # Map + API interaction
├── requirements.txt
├── .gitignore
├── LICENSE
└── README.md
```

## Prerequisites

- Python 3.9+
- A Google Earth Engine account ([sign up](https://earthengine.google.com/signup/))
- Authenticated via `earthengine authenticate`

## Setup

```bash
# Install Python dependencies
pip install -r requirements.txt

# Authenticate with Earth Engine (one-time)
earthengine authenticate
```

## Running

### Backend
```bash
cd backend
python app.py
```
The API starts at `http://localhost:5000`.

### Frontend
Open `frontend/index.html` in your browser, or serve it:
```bash
cd frontend
python -m http.server 8080
```
Then visit `http://localhost:8080`.

## Usage

1. Draw a polygon on the map to define your Area of Interest.
2. Set pre-flood and post-flood date ranges.
3. Adjust SAR parameters if needed (polarization, pass direction, threshold).
4. Click **Analyze Flood**.
5. View results: flood area, exposed population, affected cropland & urban areas.
6. Toggle map layers on/off from the sidebar.

## How It Works

- Loads Sentinel-1 GRD imagery for before/after periods
- Applies speckle filtering (focal mean)
- Computes ratio change detection
- Masks permanent water (JRC Global Surface Water)
- Removes small clusters and steep terrain
- Calculates affected cropland & urban via Dynamic World
- Estimates exposed population via GHSL

## License

MIT
