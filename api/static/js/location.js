/* CloudGuard — Location Search, History, Geolocation */

const Location = {
  // Search with debounce
  _searchTimeout: null,
  _selectedIdx: -1,

  initSearch(inputEl, dropdownEl, onSelect) {
    this._input = inputEl;
    this._dropdown = dropdownEl;
    this._onSelect = onSelect;

    inputEl.addEventListener('input', () => {
      clearTimeout(this._searchTimeout);
      const q = inputEl.value.trim();
      if (q.length < 2) { this.closeDropdown(); return; }
      this._searchTimeout = setTimeout(() => this.search(q), 300);
    });

    inputEl.addEventListener('keydown', (e) => {
      const items = dropdownEl.querySelectorAll('.search-dropdown-item');
      if (e.key === 'ArrowDown') { e.preventDefault(); this._selectedIdx = Math.min(this._selectedIdx + 1, items.length - 1); this._highlightItem(items); }
      else if (e.key === 'ArrowUp') { e.preventDefault(); this._selectedIdx = Math.max(this._selectedIdx - 1, 0); this._highlightItem(items); }
      else if (e.key === 'Enter' && this._selectedIdx >= 0 && items[this._selectedIdx]) {
        e.preventDefault(); items[this._selectedIdx].click();
      } else if (e.key === 'Escape') { this.closeDropdown(); }
    });

    document.addEventListener('click', (e) => {
      if (!inputEl.contains(e.target) && !dropdownEl.contains(e.target)) this.closeDropdown();
    });
  },

  _highlightItem(items) {
    items.forEach((el, i) => el.classList.toggle('selected', i === this._selectedIdx));
    if (items[this._selectedIdx]) items[this._selectedIdx].scrollIntoView({ block: 'nearest' });
  },

  async search(query) {
    try {
      const results = await API.geocode(query);
      this._selectedIdx = -1;
      if (!results.length) { this.closeDropdown(); return; }
      this._dropdown.innerHTML = results.map((r, i) => `
        <div class="search-dropdown-item" data-idx="${i}">
          <div class="sdi-place">${r.place || query}</div>
          <div class="sdi-detail">${[r.district, r.state, r.country].filter(Boolean).join(', ')}</div>
        </div>
      `).join('');
      this._dropdown.style.display = 'block';
      this._dropdown.querySelectorAll('.search-dropdown-item').forEach((el, i) => {
        el.addEventListener('click', () => {
          this._input.value = results[i].place || query;
          this.closeDropdown();
          if (this._onSelect) this._onSelect(results[i]);
        });
      });
    } catch (e) {
      console.error('Geocode error:', e);
      this.closeDropdown();
    }
  },

  closeDropdown() {
    if (this._dropdown) this._dropdown.style.display = 'none';
    this._selectedIdx = -1;
  },

  // Reverse geocode coords
  async reverseGeocode(lat, lon) {
    return API.reverseGeocode(lat, lon);
  },

  // Use browser geolocation
  getCurrentPosition() {
    return new Promise((resolve, reject) => {
      if (!navigator.geolocation) {
        reject(new Error('Geolocation is not supported by your browser'));
        return;
      }
      navigator.geolocation.getCurrentPosition(
        (pos) => resolve({ lat: pos.coords.latitude, lon: pos.coords.longitude }),
        (err) => {
          if (err.code === 1) reject(new Error('Location permission denied. Search manually or enter coordinates.'));
          else if (err.code === 2) reject(new Error('Location unavailable. Please search manually.'));
          else reject(new Error('Location request timed out. Please try again.'));
        },
        { enableHighAccuracy: false, timeout: 10000, maximumAge: 300000 }
      );
    });
  },

  // India bounds check
  isIndia(lat, lon) {
    return lat >= 6.5 && lat <= 37.5 && lon >= 68.0 && lon <= 98.0;
  },
};

/* === Location History (localStorage) === */
const History = {
  MAX_RECENT: 20,
  KEYS: {
    recent: 'cg_recent_locations',
    predictions: 'cg_prediction_history',
  },

  _get(key) {
    try { return JSON.parse(localStorage.getItem(key)) || []; }
    catch { return []; }
  },

  _set(key, val) {
    localStorage.setItem(key, JSON.stringify(val));
  },

  addRecent(loc) {
    const recent = this._get(this.KEYS.recent).filter(
      r => !(Math.abs(r.lat - loc.lat) < 0.001 && Math.abs(r.lon - loc.lon) < 0.001)
    );
    recent.unshift({
      place: loc.place || 'Unknown',
      district: loc.district || '',
      state: loc.state || '',
      lat: loc.lat,
      lon: loc.lon,
      timestamp: Date.now(),
      riskScore: loc.riskScore || null,
      riskLevel: loc.riskLevel || null,
    });
    this._set(this.KEYS.recent, recent.slice(0, this.MAX_RECENT));
  },

  getRecent() {
    return this._get(this.KEYS.recent);
  },

  removeRecent(lat, lon) {
    const recent = this._get(this.KEYS.recent).filter(
      r => !(Math.abs(r.lat - lat) < 0.001 && Math.abs(r.lon - lon) < 0.001)
    );
    this._set(this.KEYS.recent, recent);
  },

  addPrediction(data) {
    const preds = this._get(this.KEYS.predictions);
    preds.unshift({
      place: data.place || 'Unknown',
      state: data.state || '',
      lat: data.lat,
      lon: data.lon,
      targetDate: data.targetDate,
      riskScore: data.riskScore,
      riskLevel: data.riskLevel,
      modelVersion: data.modelVersion || '1.0.0',
      timestamp: Date.now(),
    });
    this._set(this.KEYS.predictions, preds.slice(0, 100));
  },

  getPredictions() {
    return this._get(this.KEYS.predictions);
  },

  clearPredictions() {
    this._set(this.KEYS.predictions, []);
  },

  clearAll() {
    localStorage.removeItem(this.KEYS.recent);
    localStorage.removeItem(this.KEYS.predictions);
  },
};
