"""
Flask API server for the flood mapping tool.
"""

import ee
from flask import Flask, request, jsonify
from flask_cors import CORS
from flood_analysis import initialize_ee, run_flood_analysis

app = Flask(__name__)
CORS(app)

# Track EE initialization state
_ee_initialized = False

# Admin boundary collections
ADMIN0 = "projects/sat-io/open-datasets/geoboundaries/CGAZ_ADM0"
ADMIN1 = "projects/sat-io/open-datasets/geoboundaries/CGAZ_ADM1"
ADMIN2 = "projects/sat-io/open-datasets/geoboundaries/CGAZ_ADM2"


@app.route("/api/init", methods=["POST"])
def init_ee():
    """Initialize Earth Engine with the given project name."""
    global _ee_initialized
    try:
        data = request.get_json()
        project = data.get("project")
        if not project:
            return jsonify({"error": "Missing 'project' field"}), 400
        initialize_ee(project=project)
        _ee_initialized = True
        return jsonify({"status": "ok", "project": project})
    except Exception as e:
        _ee_initialized = False
        return jsonify({"error": str(e)}), 500


def _require_ee():
    """Return an error response if EE is not initialized, else None."""
    if not _ee_initialized:
        return jsonify({"error": "Earth Engine not initialized. Call /api/init first."}), 503
    return None


@app.route("/api/admin0", methods=["GET"])
def get_admin0():
    """Return list of countries."""
    err = _require_ee()
    if err: return err
    try:
        fc = ee.FeatureCollection(ADMIN0)
        names = fc.aggregate_array("shapeName").distinct().sort().getInfo()
        return jsonify({"items": names})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/admin1", methods=["GET"])
def get_admin1():
    """Return states/provinces for a given country name."""
    err = _require_ee()
    if err: return err
    try:
        country = request.args.get("country")
        if not country:
            return jsonify({"error": "Missing 'country' parameter"}), 400
        # Look up the ISO code from admin0
        admin0_fc = ee.FeatureCollection(ADMIN0).filter(
            ee.Filter.eq("shapeName", country)
        )
        iso_code = admin0_fc.first().get("shapeISO").getInfo()
        fc = ee.FeatureCollection(ADMIN1).filter(
            ee.Filter.eq("shapeGroup", iso_code)
        )
        names = fc.aggregate_array("shapeName").distinct().sort().getInfo()
        return jsonify({"items": names})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/admin2", methods=["GET"])
def get_admin2():
    """Return districts for a given state/province name."""
    err = _require_ee()
    if err: return err
    try:
        admin1_name = request.args.get("admin1")
        if not admin1_name:
            return jsonify({"error": "Missing 'admin1' parameter"}), 400
        fc = ee.FeatureCollection(ADMIN2).filter(
            ee.Filter.eq("ADM1_shape", admin1_name)
        )
        names = fc.aggregate_array("shapeName").distinct().sort().getInfo()
        return jsonify({"items": names})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/admin_geometry", methods=["GET"])
def get_admin_geometry():
    """Return GeoJSON geometry for a selected admin boundary."""
    err = _require_ee()
    if err: return err
    try:
        level = request.args.get("level")  # "0", "1", or "2"
        name = request.args.get("name")
        if not level or not name:
            return jsonify({"error": "Missing 'level' or 'name'"}), 400

        collections = {"0": ADMIN0, "1": ADMIN1, "2": ADMIN2}
        if level not in collections:
            return jsonify({"error": "Invalid level (use 0, 1, or 2)"}), 400

        fc = ee.FeatureCollection(collections[level]).filter(
            ee.Filter.eq("shapeName", name)
        )
        geojson = fc.geometry().getInfo()
        return jsonify({"geometry": geojson})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/analyze", methods=["POST"])
def analyze():
    """
    POST JSON body with analysis parameters.
    Returns flood stats + EE tile URLs.
    """
    err = _require_ee()
    if err: return err
    try:
        params = request.get_json()
        required = ["before_start", "before_end", "after_start", "after_end", "aoi"]
        for key in required:
            if key not in params:
                return jsonify({"error": f"Missing required field: {key}"}), 400

        result = run_flood_analysis(params)
        return jsonify(result)
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/health", methods=["GET"])
def health():
    return jsonify({"status": "ok"})


if __name__ == "__main__":
    import logging
    log = logging.getLogger("werkzeug")
    log.setLevel(logging.ERROR)
    print("Backend running at http://localhost:5000")
    print("Open frontend at http://localhost:8080")
    app.run(debug=False, port=5000)
