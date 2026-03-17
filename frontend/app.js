const API_URL = "http://localhost:5000/api";

// ---- Map setup ----
const map = L.map("map").setView([-19.5, 34.5], 7);
L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
  attribution: "&copy; OpenStreetMap contributors",
  maxZoom: 18,
}).addTo(map);

// ---- Drawing controls ----
const drawnItems = new L.FeatureGroup();
map.addLayer(drawnItems);

const drawControl = new L.Control.Draw({
  draw: {
    polygon: true,
    rectangle: true,
    circle: false,
    circlemarker: false,
    marker: false,
    polyline: false,
  },
  edit: { featureGroup: drawnItems },
});
map.addControl(drawControl);

let aoiGeoJSON = null;
let adminBoundaryLayer = null;

// ---- Admin boundary dropdowns ----
const admin0Select = document.getElementById("admin0");
const admin1Select = document.getElementById("admin1");
const admin2Select = document.getElementById("admin2");
const useAdminBtn = document.getElementById("use-admin-btn");

function populateSelect(select, items, placeholder) {
  select.innerHTML = "";
  const opt = document.createElement("option");
  opt.value = "";
  opt.textContent = placeholder;
  select.appendChild(opt);
  for (const item of items) {
    const o = document.createElement("option");
    o.value = item;
    o.textContent = item;
    select.appendChild(o);
  }
  select.disabled = false;
}

// ---- Project initialization modal ----
const projectModal = document.getElementById("project-modal");
const projectInput = document.getElementById("project-name");
const projectBtn = document.getElementById("project-submit-btn");
const projectError = document.getElementById("project-error");

projectBtn.addEventListener("click", initProject);
projectInput.addEventListener("keydown", (e) => { if (e.key === "Enter") initProject(); });

async function initProject() {
  const project = projectInput.value.trim();
  if (!project) { projectError.textContent = "Please enter a project name."; projectError.classList.remove("hidden"); return; }

  projectBtn.disabled = true;
  projectBtn.textContent = "Connecting…";
  projectError.classList.add("hidden");

  try {
    const res = await fetch(`${API_URL}/init`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ project }),
    });
    const data = await res.json();
    if (data.error) throw new Error(data.error);

    projectModal.classList.add("hidden");
    loadCountries();
  } catch (err) {
    projectError.textContent = "Failed: " + err.message;
    projectError.classList.remove("hidden");
  } finally {
    projectBtn.disabled = false;
    projectBtn.textContent = "Connect";
  }
}

// Load countries after EE is initialized
async function loadCountries() {
  try {
    const res = await fetch(`${API_URL}/admin0`);
    const data = await res.json();
    if (data.items) populateSelect(admin0Select, data.items, "— Select country —");
  } catch {
    admin0Select.innerHTML = "<option>— Failed to load —</option>";
  }
}

admin0Select.addEventListener("change", async () => {
  admin1Select.innerHTML = "<option>— Loading… —</option>";
  admin1Select.disabled = true;
  admin2Select.innerHTML = "<option>— Select state first —</option>";
  admin2Select.disabled = true;
  useAdminBtn.disabled = true;

  const country = admin0Select.value;
  if (!country) return;

  // We need the ISO code (shapeGroup) — for geoboundaries the shapeName is the
  // display name and shapeISO / shapeGroup is the ISO code. The admin1 endpoint
  // filters by shapeGroup which is the ISO3 code. We'll pass the country name
  // and let the backend figure it out. But the current endpoint filters by
  // shapeGroup. Let's update: we'll pass the country name and resolve server-side.
  try {
    const res = await fetch(`${API_URL}/admin1?country=${encodeURIComponent(country)}`);
    const data = await res.json();
    if (data.items) populateSelect(admin1Select, data.items, "— Select state/province —");
  } catch {
    admin1Select.innerHTML = "<option>— Failed to load —</option>";
  }

  // Enable "Use" at country level
  useAdminBtn.disabled = false;
});

admin1Select.addEventListener("change", async () => {
  admin2Select.innerHTML = "<option>— Loading… —</option>";
  admin2Select.disabled = true;

  const admin1Name = admin1Select.value;
  if (!admin1Name) { useAdminBtn.disabled = !admin0Select.value; return; }

  try {
    const res = await fetch(`${API_URL}/admin2?admin1=${encodeURIComponent(admin1Name)}`);
    const data = await res.json();
    if (data.items && data.items.length > 0) {
      populateSelect(admin2Select, data.items, "— Select district —");
    } else {
      admin2Select.innerHTML = "<option>— No districts —</option>";
    }
  } catch {
    admin2Select.innerHTML = "<option>— Failed to load —</option>";
  }

  useAdminBtn.disabled = false;
});

admin2Select.addEventListener("change", () => {
  useAdminBtn.disabled = false;
});

useAdminBtn.addEventListener("click", async () => {
  // Determine the most specific selection
  let level, name;
  if (admin2Select.value) { level = "2"; name = admin2Select.value; }
  else if (admin1Select.value) { level = "1"; name = admin1Select.value; }
  else if (admin0Select.value) { level = "0"; name = admin0Select.value; }
  else { alert("Select a boundary first."); return; }

  useAdminBtn.disabled = true;
  useAdminBtn.textContent = "Loading boundary…";

  try {
    const res = await fetch(`${API_URL}/admin_geometry?level=${level}&name=${encodeURIComponent(name)}`);
    const data = await res.json();
    if (data.error) throw new Error(data.error);

    aoiGeoJSON = data.geometry;

    // Show on map
    if (adminBoundaryLayer) map.removeLayer(adminBoundaryLayer);
    drawnItems.clearLayers();
    adminBoundaryLayer = L.geoJSON(aoiGeoJSON, { style: { color: "#e63946", weight: 2, fillOpacity: 0.1 } }).addTo(map);
    map.fitBounds(adminBoundaryLayer.getBounds());
  } catch (err) {
    alert("Failed to load boundary: " + err.message);
  } finally {
    useAdminBtn.disabled = false;
    useAdminBtn.textContent = "Use Selected Boundary";
  }
});

map.on(L.Draw.Event.CREATED, (e) => {
  drawnItems.clearLayers();
  if (adminBoundaryLayer) { map.removeLayer(adminBoundaryLayer); adminBoundaryLayer = null; }
  drawnItems.addLayer(e.layer);
  aoiGeoJSON = e.layer.toGeoJSON().geometry;
});

// ---- EE tile layers ----
const eeLayers = {};

function addEELayer(name, urlTemplate, visible) {
  const layer = L.tileLayer(urlTemplate, { maxZoom: 18, opacity: 0.7 });
  if (visible) layer.addTo(map);
  eeLayers[name] = { layer, visible };
}

function buildLayerToggles() {
  const container = document.getElementById("layer-toggles");
  container.innerHTML = "";
  for (const [name, info] of Object.entries(eeLayers)) {
    const label = document.createElement("label");
    const cb = document.createElement("input");
    cb.type = "checkbox";
    cb.checked = info.visible;
    cb.addEventListener("change", () => {
      if (cb.checked) {
        info.layer.addTo(map);
        info.visible = true;
      } else {
        map.removeLayer(info.layer);
        info.visible = false;
      }
    });
    label.appendChild(cb);
    label.appendChild(document.createTextNode(name));
    container.appendChild(label);
  }
}

// ---- Form submission ----
document.getElementById("params-form").addEventListener("submit", async (e) => {
  e.preventDefault();

  if (!aoiGeoJSON) {
    alert("Please draw a polygon on the map first to define the Area of Interest.");
    return;
  }

  const params = {
    before_start: document.getElementById("before_start").value,
    before_end: document.getElementById("before_end").value,
    after_start: document.getElementById("after_start").value,
    after_end: document.getElementById("after_end").value,
    polarization: document.getElementById("polarization").value,
    pass_direction: document.getElementById("pass_direction").value,
    difference_threshold: parseFloat(document.getElementById("threshold").value),
    aoi: aoiGeoJSON,
  };

  const btn = document.getElementById("analyze-btn");
  const loading = document.getElementById("loading");
  const results = document.getElementById("results");
  const layersPanel = document.getElementById("layers-panel");

  btn.disabled = true;
  loading.classList.remove("hidden");
  results.classList.add("hidden");
  layersPanel.classList.add("hidden");

  // Clear old EE layers
  for (const info of Object.values(eeLayers)) map.removeLayer(info.layer);
  for (const key of Object.keys(eeLayers)) delete eeLayers[key];

  try {
    const res = await fetch(`${API_URL}/analyze`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(params),
    });
    const data = await res.json();
    if (data.error) throw new Error(data.error);

    // Populate stats
    document.getElementById("stat-flood").textContent = data.stats.flood_area_ha;
    document.getElementById("stat-pop").textContent = data.stats.exposed_population;
    document.getElementById("stat-crop").textContent = data.stats.affected_cropland_ha;
    document.getElementById("stat-urban").textContent = data.stats.affected_urban_ha;
    results.classList.remove("hidden");

    // Add tile layers
    const layerDefs = [
      ["Before Flood", data.tiles.before, false],
      ["After Flood", data.tiles.after, false],
      ["Difference", data.tiles.difference, false],
      ["Flooded Areas", data.tiles.flooded, true],
      ["Cropland", data.tiles.cropland, false],
      ["Affected Cropland", data.tiles.cropland_affected, true],
      ["Urban", data.tiles.urban, false],
      ["Affected Urban", data.tiles.urban_affected, true],
      ["Exposed Population", data.tiles.population_exposed, true],
    ];
    for (const [name, url, vis] of layerDefs) addEELayer(name, url, vis);
    buildLayerToggles();
    layersPanel.classList.remove("hidden");
  } catch (err) {
    alert("Analysis failed: " + err.message);
  } finally {
    btn.disabled = false;
    loading.classList.add("hidden");
  }
});
