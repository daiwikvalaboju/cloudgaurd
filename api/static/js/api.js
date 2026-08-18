/* CloudGuard — API Client */
const API = {
  base: '',

  async get(path, params = {}) {
    const url = new URL(path, window.location.origin);
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null) url.searchParams.set(k, v);
    });
    const r = await fetch(url);
    if (!r.ok) {
      const j = await r.json().catch(() => ({}));
      throw new Error(j.detail || `Request failed (${r.status})`);
    }
    return r.json();
  },

  forecast(lat, lon, days = 3) {
    return this.get('/forecast', { lat, lon, days });
  },

  geocode(query) {
    return this.get('/api/geocode', { query, limit: 5 });
  },

  reverseGeocode(lat, lon) {
    return this.get('/api/reverse-geocode', { lat, lon });
  },

  events(state) {
    return this.get('/api/events', state ? { state } : {});
  },

  modelInfo() {
    return this.get('/api/model-info');
  },

  riskScale() {
    return this.get('/api/risk-scale');
  },

  health() {
    return this.get('/health');
  }
};
