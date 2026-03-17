"""
Flood Mapping using Sentinel-1 SAR data on Google Earth Engine (Python API).
Converted from GEE JavaScript to Python.
"""

import ee


def initialize_ee(project: str = None):
    """Authenticate and initialize Earth Engine with a cloud project."""
    try:
        ee.Initialize(project=project)
    except Exception:
        ee.Authenticate()
        ee.Initialize(project=project)


def run_flood_analysis(params: dict) -> dict:
    """
    Run the full SAR-based flood detection pipeline.

    Args:
        params: dict with keys:
            - before_start, before_end: pre-flood date range
            - after_start, after_end: post-flood date range
            - polarization: 'VH' or 'VV'
            - pass_direction: 'ASCENDING' or 'DESCENDING'
            - difference_threshold: float (e.g. 1.25)
            - aoi: GeoJSON geometry dict for the area of interest

    Returns:
        dict with flood stats and tile URLs for map layers.
    """
    before_start = params["before_start"]
    before_end = params["before_end"]
    after_start = params["after_start"]
    after_end = params["after_end"]
    polarization = params.get("polarization", "VH")
    pass_direction = params.get("pass_direction", "DESCENDING")
    difference_threshold = params.get("difference_threshold", 1.25)
    aoi_geojson = params["aoi"]

    aoi = ee.Geometry(aoi_geojson)

    # ---- Load & filter Sentinel-1 ----
    collection = (
        ee.ImageCollection("COPERNICUS/S1_GRD")
        .filter(ee.Filter.eq("instrumentMode", "IW"))
        .filter(ee.Filter.listContains("transmitterReceiverPolarisation", polarization))
        .filter(ee.Filter.eq("orbitProperties_pass", pass_direction))
        .filterBounds(aoi)
        .select(polarization)
    )

    before_collection = collection.filterDate(before_start, before_end)
    after_collection = collection.filterDate(after_start, after_end)

    before = before_collection.mosaic().clip(aoi)
    after = after_collection.mosaic().clip(aoi)

    # Speckle filtering
    smoothing_radius = 50
    before_filtered = before.focal_mean(smoothing_radius, "circle", "meters")
    after_filtered = after.focal_mean(smoothing_radius, "circle", "meters")

    # ---- Change detection ----
    difference = after_filtered.divide(before_filtered)
    flooded_raw = difference.gt(difference_threshold)

    # Remove permanent water
    swater = ee.Image("JRC/GSW1_0/GlobalSurfaceWater").select("seasonality")
    swater_mask = swater.gte(10).updateMask(swater.gte(10))
    flooded_mask = flooded_raw.where(swater_mask, 0)
    flooded = flooded_mask.updateMask(flooded_mask)

    # Remove small clusters
    flooded = flooded.updateMask(flooded.connectedPixelCount().gte(8))

    # Remove steep terrain
    DEM = ee.Image("WWF/HydroSHEDS/03VFDEM")
    slope = ee.Algorithms.Terrain(DEM).select("slope")
    flooded = flooded.updateMask(slope.lt(5))

    # ---- Flood area ----
    flood_pixelarea = flooded.multiply(ee.Image.pixelArea())
    flood_stats = flood_pixelarea.reduceRegion(
        reducer=ee.Reducer.sum(), geometry=aoi, scale=10, bestEffort=True
    )
    flood_area_ha = flood_stats.getNumber(polarization).divide(10000).round()

    # ---- Population exposure ----
    population_count = ee.Image(
        "JRC/GHSL/P2016/POP_GPW_GLOBE_V1/2015"
    ).clip(aoi)
    GHSL_proj = population_count.projection()
    flooded_res1 = flooded.reproject(crs=GHSL_proj)
    population_exposed = population_count.updateMask(flooded_res1).updateMask(
        population_count
    )
    pop_stats = population_exposed.reduceRegion(
        reducer=ee.Reducer.sum(), geometry=aoi, scale=250, maxPixels=1e9
    )
    number_pp_exposed = pop_stats.getNumber("population_count").round()

    # ---- Dynamic World: cropland & urban ----
    dw = (
        ee.ImageCollection("GOOGLE/DYNAMICWORLD/V1")
        .filterDate(before_end, after_end)
        .filterBounds(aoi)
    )
    dw_mosaic = dw.select("label").mode().clip(aoi)
    DW_proj = dw_mosaic.projection()
    flooded_res = flooded.reproject(crs=DW_proj)

    # Cropland (class 3)
    cropland = dw_mosaic.updateMask(dw_mosaic.eq(3))
    cropland_affected = flooded_res.updateMask(cropland)
    crop_area_ha = (
        cropland_affected.multiply(ee.Image.pixelArea())
        .reduceRegion(
            reducer=ee.Reducer.sum(),
            geometry=aoi,
            scale=10,
            maxPixels=1e13,
        )
        .getNumber("label")
        .divide(10000)
        .round()
    )

    # Urban (class 7)
    urban = dw_mosaic.updateMask(dw_mosaic.eq(7))
    urban_affected = flooded_res.updateMask(urban)
    urban_area_ha = (
        urban_affected.multiply(ee.Image.pixelArea())
        .reduceRegion(
            reducer=ee.Reducer.sum(),
            geometry=aoi,
            scale=10,
            bestEffort=True,
            maxPixels=1e13,
        )
        .getNumber("label")
        .divide(10000)
        .round()
    )

    # ---- Build tile URLs for frontend map ----
    def _tile_url(image, vis):
        map_id = image.getMapId(vis)
        return map_id["tile_fetcher"].url_format

    tiles = {
        "before": _tile_url(before_filtered, {"min": -25, "max": 0}),
        "after": _tile_url(after_filtered, {"min": -25, "max": 0}),
        "difference": _tile_url(difference, {"min": 0, "max": 2}),
        "flooded": _tile_url(flooded, {"palette": ["0000FF"]}),
        "cropland": _tile_url(cropland, {"palette": ["30b21c"]}),
        "cropland_affected": _tile_url(cropland_affected, {"palette": ["30b21c"]}),
        "urban": _tile_url(urban, {"palette": ["grey"]}),
        "urban_affected": _tile_url(urban_affected, {"palette": ["black"]}),
        "population_exposed": _tile_url(
            population_exposed,
            {"min": 0, "max": 200, "palette": ["yellow", "orange", "red"]},
        ),
    }

    # ---- Collect stats (getInfo triggers server-side compute) ----
    stats = {
        "flood_area_ha": flood_area_ha.getInfo(),
        "exposed_population": number_pp_exposed.getInfo(),
        "affected_cropland_ha": crop_area_ha.getInfo(),
        "affected_urban_ha": urban_area_ha.getInfo(),
    }

    return {"stats": stats, "tiles": tiles}
