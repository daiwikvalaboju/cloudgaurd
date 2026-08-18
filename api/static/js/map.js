/* CloudGuard — Map Integration (Leaflet) */

const Map = {
  _map: null,
  _eventsLayer: null,
  _markerLayer: null,

  init(containerId, center = [22.5, 82], zoom = 5) {
    if (this._map) { this._map.remove(); this._map = null; }
    this._map = L.map(containerId, {
      center, zoom,
      zoomControl: true,
      attributionControl: true,
    });

    L.tileLayer('https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png', {
      attribution: '&copy; OpenStreetMap &copy; CARTO',
      maxZoom: 18,
    }).addTo(this._map);

    this._eventsLayer = L.layerGroup().addTo(this._map);
    this._markerLayer = L.layerGroup().addTo(this._map);

    setTimeout(() => this._map.invalidateSize(), 100);
    return this._map;
  },

  addMarker(lat, lon, label, color = '#38d5ff') {
    const icon = L.divIcon({
      className: 'custom-marker',
      html: `<div style="width:12px;height:12px;background:${color};border:2px solid #fff;border-radius:50%;box-shadow:0 0 6px ${color}"></div>`,
      iconSize: [12, 12],
      iconAnchor: [6, 6],
    });
    const m = L.marker([lat, lon], { icon }).addTo(this._markerLayer);
    if (label) m.bindPopup(`<b>${label}</b><br>${lat.toFixed(4)}, ${lon.toFixed(4)}`);
    return m;
  },

  clearMarkers() { this._markerLayer.clearLayers(); },

  async loadEvents(events) {
    this._eventsLayer.clearLayers();
    events.forEach(e => {
      if (e.lat == null || e.lon == null) return;
      const icon = L.divIcon({
        className: 'event-marker',
        html: '<div style="width:8px;height:8px;background:#ef4444;border:1px solid #fca5a5;border-radius:50%;opacity:0.8"></div>',
        iconSize: [8, 8],
        iconAnchor: [4, 4],
      });
      const m = L.marker([e.lat, e.lon], { icon }).addTo(this._eventsLayer);
      m.bindPopup(`
        <b>${e.location}</b>, ${e.state}<br>
        <span style="font-size:12px;color:#666">${e.date}</span>
        ${e.deaths ? `<br><span style="font-size:12px;color:#c00">${e.deaths} deaths</span>` : ''}
        ${e.source ? `<br><span style="font-size:11px;color:#888">${e.source}</span>` : ''}
      `);
    });
  },

  fitBounds(bounds) {
    if (this._map && bounds) this._map.fitBounds(bounds, { padding: [30, 30] });
  },

  resize() { if (this._map) this._map.invalidateSize(); }
};
