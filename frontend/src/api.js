const API_URL = (window.__CONFIG__ && window.__CONFIG__.API_URL) || "http://localhost:8000";

class ApiClient {
  constructor() {
    this.token = null;
    this.adminToken = null;
  }

  setToken(token) {
    this.token = token;
  }

  setAdminToken(token) {
    this.adminToken = token;
  }

  headers(useAdmin = false) {
    const h = { "Content-Type": "application/json" };
    if (useAdmin && this.adminToken) {
      h["Authorization"] = `Bearer ${this.adminToken}`;
    } else if (this.token) {
      h["Authorization"] = `Bearer ${this.token}`;
    }
    return h;
  }

  async get(path, useAdmin = false) {
    const res = await fetch(`${API_URL}/api${path}`, { headers: this.headers(useAdmin) });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: res.statusText }));
      throw new Error(err.detail || "API error");
    }
    return res.json();
  }

  async post(path, body = null, useAdmin = false) {
    const res = await fetch(`${API_URL}/api${path}`, {
      method: "POST",
      headers: this.headers(useAdmin),
      body: body ? JSON.stringify(body) : undefined,
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: res.statusText }));
      throw new Error(err.detail || "API error");
    }
    return res.json();
  }

  async patch(path, body = null, useAdmin = false) {
    const res = await fetch(`${API_URL}/api${path}`, {
      method: "PATCH",
      headers: this.headers(useAdmin),
      body: body ? JSON.stringify(body) : undefined,
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: res.statusText }));
      throw new Error(err.detail || "API error");
    }
    return res.json();
  }

  async del(path, useAdmin = false) {
    const res = await fetch(`${API_URL}/api${path}`, {
      method: "DELETE",
      headers: this.headers(useAdmin),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: res.statusText }));
      throw new Error(err.detail || "API error");
    }
    return res.json();
  }

  // ── Auth ──
  getLichessAuthUrl() { return this.get("/auth/lichess/url"); }
  lichessCallback(code, state) { return this.get(`/auth/lichess/callback?code=${code}&state=${state}`); }
  getMe() { return this.get("/auth/me"); }

  // ── Players ──
  getPlayers() { return this.get("/players"); }
  getPlayer(id) { return this.get(`/players/${id}`); }
  getPlayerCard(id) { return this.get(`/players/${id}/tournament-card`); }

  // ── Rounds ──
  getRounds() { return this.get("/rounds"); }
  getRound(num) { return this.get(`/rounds/${num}`); }
  getStats() { return this.get("/rounds/stats/tournament"); }
  getMyTournament() { return this.get("/rounds/my/tournament"); }
  submitResult(roundNum, pairingId, data) {
    return this.post(`/rounds/${roundNum}/pairings/${pairingId}/result`, data);
  }

  // ── Admin ──
  addPlayer(data) { return this.post("/admin/players", data, true); }
  async importCsv(csvText) {
    const formData = new FormData();
    const blob = new Blob([csvText], { type: "text/csv" });
    formData.append("file", blob, "players.csv");
    const res = await fetch(`${API_URL}/api/admin/players/import-csv`, {
      method: "POST",
      headers: { "Authorization": `Bearer ${this.adminToken}` },
      body: formData,
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: res.statusText }));
      throw new Error(err.detail || "API error");
    }
    return res.json();
  }
  togglePlayerActive(id) { return this.patch(`/admin/players/${id}/toggle-active`, null, true); }
  updatePlayer(id, data) { return this.patch(`/admin/players/${id}`, data, true); }
  deletePlayer(id) { return this.del(`/admin/players/${id}`, true); }

  initAllRounds() { return this.post("/admin/rounds/init-all", null, true); }
  generatePairings(roundNum) { return this.post(`/admin/rounds/${roundNum}/generate-pairings`, null, true); }
  deletePairings(roundNum) { return this.del(`/admin/rounds/${roundNum}/pairings`, true); }
  closeRound(roundNum) { return this.post(`/admin/rounds/${roundNum}/close`, null, true); }

  getPendingResults() { return this.get("/admin/pending-results", true); }
  validateResult(pairingId) { return this.post(`/admin/pairings/${pairingId}/validate`, null, true); }
  rejectResult(pairingId) { return this.post(`/admin/pairings/${pairingId}/reject`, null, true); }
  adminSetResult(data) { return this.post("/admin/pairings/admin-result", data, true); }
  importLichessResults(roundNum) { return this.post(`/admin/rounds/${roundNum}/import-lichess`, null, true); }
  toggleStandings() { return this.post("/admin/settings/toggle-standings", null, true); }

  // ── Standings & Settings ──
  getStandings() { return this.get("/rounds/standings/all"); }
  getSettings() { return this.get("/rounds/settings/tournament"); }
}

const api = new ApiClient();
export default api;
