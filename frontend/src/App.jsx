import React, { useState, useEffect, useCallback } from "react";
import api from "./api";
import translations from "./i18n";
import themesDef from "./themes";

// ── Shared UI components ──

const Card = ({ children, th, style = {} }) => (
  <div style={{ background: th.bgCard, border: `1px solid ${th.border}`, borderRadius: 12, overflow: "hidden", ...style }}>
    {children}
  </div>
);

const SectionTitle = ({ children, color }) => (
  <h2 style={{ fontSize: 13, fontWeight: 700, letterSpacing: "1.5px", color: color || "inherit", margin: 0, textTransform: "uppercase", opacity: 0.7 }}>
    {children}
  </h2>
);

const StatusBadge = ({ status, L, th }) => {
  const map = {
    validated: { bg: th.greenBg, color: th.green, label: L.validated },
    pending: { bg: th.yellowBg, color: th.yellow, label: L.pending },
    playing: { bg: th.blueBg, color: th.blue, label: L.playing },
    bye: { bg: th.bgHover, color: th.textMuted, label: L.exempt },
  };
  const s = map[status] || map.playing;
  return (
    <span style={{ background: s.bg, color: s.color, padding: "3px 10px", borderRadius: 20, fontSize: 11, fontWeight: 600, letterSpacing: "0.5px", textTransform: "uppercase" }}>
      {s.label}
    </span>
  );
};

const Btn = ({ children, bg, color, border, onClick, style = {}, disabled = false }) => (
  <button onClick={onClick} disabled={disabled} style={{
    background: bg, color, border: `1px solid ${border}`, padding: "8px 20px", borderRadius: 8,
    cursor: disabled ? "not-allowed" : "pointer", fontSize: 12, fontWeight: 700,
    fontFamily: "inherit", opacity: disabled ? 0.5 : 1, ...style,
  }}>{children}</button>
);

// ── Main App ──

export default function App() {
  // ── Persisted state (survives refresh) ──
  const [lang, setLang] = useState(() => sessionStorage.getItem("chess_lang") || "fr");
  const [theme, setTheme] = useState(() => sessionStorage.getItem("chess_theme") || "dark");
  const [activeTab, setActiveTab] = useState("dashboard");
  const [player, setPlayer] = useState(() => {
    try { const p = sessionStorage.getItem("chess_player"); return p ? JSON.parse(p) : null; } catch { return null; }
  });
  const [isTeamMember, setIsTeamMember] = useState(() => sessionStorage.getItem("chess_team_member") === "true");
  const [adminMode, setAdminMode] = useState(() => sessionStorage.getItem("chess_admin") === "true");
  const [adminTokenInput, setAdminTokenInput] = useState(() => sessionStorage.getItem("chess_admin_token") || "");

  // Restore API tokens on mount
  useEffect(() => {
    const token = sessionStorage.getItem("chess_jwt");
    if (token) api.setToken(token);
    const adminToken = sessionStorage.getItem("chess_admin_token");
    if (adminToken && adminMode) api.setAdminToken(adminToken);
  }, [adminMode]);

  // Data
  const [stats, setStats] = useState(null);
  const [rounds, setRounds] = useState([]);
  const [players, setPlayers] = useState([]);
  const [myTournament, setMyTournament] = useState(null);
  const [pendingResults, setPendingResults] = useState([]);
  const [selectedRound, setSelectedRound] = useState(1);
  const [standings, setStandings] = useState(null);
  const [tournamentSettings, setTournamentSettings] = useState(null);

  // Form state
  const [isOtb, setIsOtb] = useState(false);
  const [gameUrl, setGameUrl] = useState("");
  const [playerSearch, setPlayerSearch] = useState("");
  const [csvContent, setCsvContent] = useState("");
  const [showCsvImport, setShowCsvImport] = useState(false);
  const [adminResult, setAdminResult] = useState("");
  const [adminPairingId, setAdminPairingId] = useState("");
  const [adminIsOtb, setAdminIsOtb] = useState(false);
  const [adminGameUrl, setAdminGameUrl] = useState("");
  const [message, setMessage] = useState(null);
  const [expandedPlayerId, setExpandedPlayerId] = useState(null);
  const [playerCard, setPlayerCard] = useState(null);
  const [editingPlayer, setEditingPlayer] = useState(null);
  const [editForm, setEditForm] = useState({ name: "", lichess_username: "", email: "" });

  // ── Persist state to sessionStorage ──
  useEffect(() => { sessionStorage.setItem("chess_lang", lang); }, [lang]);
  useEffect(() => { sessionStorage.setItem("chess_theme", theme); }, [theme]);
  useEffect(() => { sessionStorage.setItem("chess_team_member", isTeamMember ? "true" : "false"); }, [isTeamMember]);
  useEffect(() => {
    if (player) sessionStorage.setItem("chess_player", JSON.stringify(player));
    else sessionStorage.removeItem("chess_player");
  }, [player]);
  useEffect(() => { sessionStorage.setItem("chess_admin", adminMode ? "true" : "false"); }, [adminMode]);

  const L = translations[lang];
  const th = themesDef[theme];

  // ── Data loading ──

  const loadStats = useCallback(async () => {
    try { setStats(await api.getStats()); } catch (e) { console.error(e); }
  }, []);

  const loadRounds = useCallback(async () => {
    try {
      const data = await api.getRounds();
      setRounds(data);
      const active = data.find(r => r.status === "active");
      if (active) setSelectedRound(active.round_number);
    } catch (e) { console.error(e); }
  }, []);

  const loadPlayers = useCallback(async () => {
    try { setPlayers(await api.getPlayers()); } catch (e) { console.error(e); }
  }, []);

  const loadMyTournament = useCallback(async () => {
    if (!player) return;
    try { setMyTournament(await api.getMyTournament()); } catch (e) { console.error(e); }
  }, [player]);

  const loadPending = useCallback(async () => {
    if (!adminMode) return;
    try { setPendingResults(await api.getPendingResults()); } catch (e) { console.error(e); }
  }, [adminMode]);

  const loadStandings = useCallback(async () => {
    try { setStandings(await api.getStandings()); } catch (e) { console.error(e); }
  }, []);

  const loadSettings = useCallback(async () => {
    try { setTournamentSettings(await api.getSettings()); } catch (e) { console.error(e); }
  }, []);

  useEffect(() => {
    loadStats(); loadRounds(); loadPlayers(); loadSettings(); loadStandings();
  }, [loadStats, loadRounds, loadPlayers, loadSettings, loadStandings]);

  useEffect(() => { loadMyTournament(); }, [loadMyTournament]);
  useEffect(() => { loadPending(); }, [loadPending]);

  // ── Auth ──

  const handleLichessLogin = async () => {
    try {
      const { url } = await api.getLichessAuthUrl();
      window.location.href = url;
    } catch (e) { console.error(e); }
  };

  // Handle OAuth PKCE callback (code + state from Lichess redirect)
  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const code = params.get("code");
    const state = params.get("state");
    if (code && state) {
      api.lichessCallback(code, state).then(data => {
        api.setToken(data.access_token);
        sessionStorage.setItem("chess_jwt", data.access_token);
        setPlayer(data.player);
        setIsTeamMember(data.is_team_member || false);
        window.history.replaceState({}, "", window.location.pathname);
      }).catch(e => {
        console.error("OAuth callback failed:", e);
        window.history.replaceState({}, "", window.location.pathname);
      });
    }
  }, []);

  const handleAdminConnect = async () => {
    api.setAdminToken(adminTokenInput);
    try {
      // Verify token by calling an admin endpoint
      await api.getPendingResults();
      setAdminMode(true);
      sessionStorage.setItem("chess_admin_token", adminTokenInput);
      showMsg("success", "Admin connected");
    } catch (e) {
      api.setAdminToken(null);
      setAdminMode(false);
      sessionStorage.removeItem("chess_admin_token");
      showMsg("error", lang === "fr" ? "Token admin invalide" : "Invalid admin token");
    }
  };

  const showMsg = (type, text) => {
    setMessage({ type, text });
    setTimeout(() => setMessage(null), 4000);
  };

  // ── Actions ──

  const handleSubmitResult = async (result) => {
    if (!myTournament?.current_pairing) return;
    try {
      await api.submitResult(
        rounds.find(r => r.status === "active")?.round_number,
        myTournament.current_pairing.id,
        { result, is_otb: isOtb, game_url: isOtb ? null : gameUrl }
      );
      showMsg("success", L.resultSubmitted);
      loadMyTournament();
      loadRounds();
    } catch (e) { showMsg("error", e.message); }
  };

  const handleValidate = async (id) => {
    try { await api.validateResult(id); showMsg("success", "Validated"); loadPending(); loadRounds(); }
    catch (e) { showMsg("error", e.message); }
  };

  const handleReject = async (id) => {
    try { await api.rejectResult(id); showMsg("success", "Rejected"); loadPending(); loadRounds(); }
    catch (e) { showMsg("error", e.message); }
  };

  const handleAdminResult = async () => {
    if (!adminPairingId || !adminResult) return;
    try {
      await api.adminSetResult({
        pairing_id: parseInt(adminPairingId),
        result: adminResult,
        is_otb: adminIsOtb,
        game_url: adminIsOtb ? null : adminGameUrl,
      });
      showMsg("success", "Result saved");
      loadRounds(); loadPending();
    } catch (e) { showMsg("error", e.message); }
  };

  const handleGeneratePairings = async (roundNum) => {
    try {
      await api.generatePairings(roundNum);
      showMsg("success", `Pairings generated for round ${roundNum}`);
      loadRounds();
    } catch (e) { showMsg("error", e.message); }
  };

  const handleImportLichess = async (roundNum) => {
    try {
      const res = await api.importLichessResults(roundNum);
      showMsg("success", `Found ${res.found} game(s), ${res.not_found} missing`);
      loadRounds(); loadPending();
    } catch (e) { showMsg("error", e.message); }
  };

  const handleInitRounds = async () => {
    try { await api.initAllRounds(); showMsg("success", "Rounds initialized"); loadRounds(); }
    catch (e) { showMsg("error", e.message); }
  };

  const handleCloseRound = async (roundNum) => {
    try { await api.closeRound(roundNum); showMsg("success", `Round ${roundNum} closed`); loadRounds(); }
    catch (e) { showMsg("error", e.message); }
  };

  const handleImportCsv = async () => {
    try {
      const res = await api.importCsv(csvContent);
      showMsg("success", `Added ${res.added} player(s). ${res.errors.length} error(s).`);
      loadPlayers();
    } catch (e) { showMsg("error", e.message); }
  };

  const handleToggleStandings = async () => {
    try {
      const res = await api.toggleStandings();
      setTournamentSettings(res);
      loadStandings();
      showMsg("success", res.show_standings ? "Standings visible" : "Standings hidden");
    } catch (e) { showMsg("error", e.message); }
  };

  const handleExpandPlayer = async (playerId) => {
    if (expandedPlayerId === playerId) {
      setExpandedPlayerId(null);
      setPlayerCard(null);
      setEditingPlayer(null);
      return;
    }
    setExpandedPlayerId(playerId);
    setPlayerCard(null);
    setEditingPlayer(null);
    try {
      const card = await api.getPlayerCard(playerId);
      setPlayerCard(card);
    } catch (e) { console.error(e); }
  };

  const handleStartEdit = (p) => {
    setEditingPlayer(p.id);
    setEditForm({ name: p.name, lichess_username: p.lichess_username, email: p.email || "" });
  };

  const handleSaveEdit = async (playerId) => {
    try {
      await api.updatePlayer(playerId, editForm);
      setEditingPlayer(null);
      loadPlayers();
      showMsg("success", lang === "fr" ? "Joueur mis à jour" : "Player updated");
    } catch (e) { showMsg("error", e.message); }
  };

  const handleToggleActive = async (playerId) => {
    try {
      await api.togglePlayerActive(playerId);
      loadPlayers();
    } catch (e) { showMsg("error", e.message); }
  };

  // ── Derived data ──

  const currentRound = rounds.find(r => r.status === "active");
  const selectedRoundData = rounds.find(r => r.round_number === selectedRound);
  const filteredPlayers = players.filter(p =>
    p.name.toLowerCase().includes(playerSearch.toLowerCase()) ||
    p.lichess_username.toLowerCase().includes(playerSearch.toLowerCase()) ||
    (p.email || "").toLowerCase().includes(playerSearch.toLowerCase())
  );

  // All open pairings for admin override
  const openPairings = rounds.flatMap(r =>
    (r.pairings || [])
      .filter(p => p.status === "playing" || p.status === "pending")
      .map(p => ({ ...p, round_number: r.round_number }))
  );

  const standingsVisible = standings?.visible || adminMode;
  const hasFullAccess = isTeamMember || adminMode;

  const tabList = [
    { id: "dashboard", label: L.dashboard, icon: "♟" },
    ...(player && hasFullAccess ? [{ id: "mytournament", label: L.mytournament, icon: "♚" }] : []),
    ...(hasFullAccess ? [{ id: "pairings", label: L.pairings, icon: "⚔" }] : []),
    ...(hasFullAccess && standingsVisible ? [{ id: "standings", label: L.standings, icon: "🏆" }] : []),
    ...(hasFullAccess ? [{ id: "players", label: L.players, icon: "👥" }] : []),
    ...(adminMode ? [{ id: "admin", label: L.admin, icon: "⚙" }] : []),
  ];

  // ── Styles ──
  const input = {
    width: "100%", padding: "8px 12px", background: th.bgInput,
    border: `1px solid ${th.borderInput}`, borderRadius: 6,
    color: th.text, fontSize: 12, fontFamily: "inherit", outline: "none", boxSizing: "border-box",
  };

  return (
    <div style={{ minHeight: "100vh", background: th.bg, color: th.text, fontFamily: "'JetBrains Mono', monospace", transition: "background 0.3s, color 0.3s" }}>

      {/* Toast message */}
      {message && (
        <div style={{
          position: "fixed", top: 20, right: 20, zIndex: 1000, padding: "12px 20px",
          borderRadius: 8, fontSize: 12, fontWeight: 600, fontFamily: "inherit",
          background: message.type === "success" ? th.greenBg : th.redBg,
          color: message.type === "success" ? th.green : th.red,
          border: `1px solid ${message.type === "success" ? th.green : th.red}30`,
        }}>{message.text}</div>
      )}

      {/* ══════ HEADER ══════ */}
      <header style={{ background: th.bgHeader, borderBottom: `1px solid ${th.border}`, padding: "20px 24px", position: "relative", overflow: "hidden" }}>
        <div style={{ position: "absolute", top: -20, right: -20, fontSize: 120, opacity: 0.03, transform: "rotate(-15deg)", pointerEvents: "none" }}>♛</div>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 12 }}>
          <div>
            <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
              <span style={{ fontSize: 28 }}>♟</span>
              <h1 style={{ fontSize: 22, fontWeight: 800, margin: 0, color: th.text, letterSpacing: "-0.5px" }}>CIRAD CHESS OPEN</h1>
              <span style={{ background: th.greenBg, color: th.green, padding: "2px 8px", borderRadius: 4, fontSize: 10, fontWeight: 700 }}>2ÈME ÉDITION</span>
            </div>
            <p style={{ margin: "6px 0 0 40px", fontSize: 12, color: th.textFaint, letterSpacing: "1px" }}>
              SYSTÈME SUISSE • 7 RONDES • MARS—JUIN 2026
            </p>
          </div>
          <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
            <button onClick={() => setTheme(theme === "dark" ? "light" : "dark")} style={{
              background: th.bgHover, border: `1px solid ${th.border}`, borderRadius: 6,
              color: th.text, padding: "6px 10px", cursor: "pointer", fontSize: 14, fontFamily: "inherit",
            }}>{theme === "dark" ? "☀️" : "🌙"}</button>
            <button onClick={() => setLang(lang === "fr" ? "en" : "fr")} style={{
              background: th.bgHover, border: `1px solid ${th.border}`, borderRadius: 6,
              color: th.text, padding: "6px 12px", cursor: "pointer", fontSize: 12, fontFamily: "inherit",
            }}>{lang === "fr" ? "🇫🇷 FR" : "🇬🇧 EN"}</button>
            {player ? (
              <div style={{ display: "flex", alignItems: "center", gap: 8, background: th.bgHover, padding: "6px 14px", borderRadius: 8, border: `1px solid ${th.border}` }}>
                <div style={{ width: 28, height: 28, borderRadius: "50%", background: th.accent, display: "flex", alignItems: "center", justifyContent: "center", fontSize: 13, fontWeight: 700, color: "#fff" }}>
                  {player.name[0]}
                </div>
                <div>
                  <div style={{ fontSize: 12, fontWeight: 600 }}>{player.name}</div>
                  <div style={{ fontSize: 10, color: th.textFaint }}>via Lichess • {player.lichess_rating}</div>
                </div>
              </div>
            ) : (
              <Btn bg={th.accent} color="#fff" border={th.accent} onClick={handleLichessLogin}>
                {L.login}
              </Btn>
            )}
          </div>
        </div>
      </header>

      {/* ══════ NAV ══════ */}
      <nav style={{ display: "flex", gap: 2, padding: "0 24px", background: th.nav, borderBottom: `1px solid ${th.border}`, overflowX: "auto" }}>
        {tabList.map(tab => (
          <button key={tab.id} onClick={() => setActiveTab(tab.id)} style={{
            background: activeTab === tab.id ? th.bgHover : "transparent",
            border: "none", borderBottom: activeTab === tab.id ? `2px solid ${th.accent}` : "2px solid transparent",
            color: activeTab === tab.id ? th.text : th.textFaint,
            padding: "14px 18px", cursor: "pointer", fontSize: 12, fontFamily: "inherit",
            fontWeight: 600, letterSpacing: "0.5px", whiteSpace: "nowrap",
          }}>
            <span style={{ marginRight: 6 }}>{tab.icon}</span>{tab.label}
          </button>
        ))}
        {/* Admin token input in nav */}
        {!adminMode && (
          <div style={{ marginLeft: "auto", display: "flex", alignItems: "center", gap: 6, padding: "8px 0" }}>
            <input type="password" placeholder={L.adminTokenPlaceholder} value={adminTokenInput}
              onChange={e => setAdminTokenInput(e.target.value)}
              style={{ ...input, width: 160, padding: "4px 8px", fontSize: 10 }}
              onKeyDown={e => e.key === "Enter" && handleAdminConnect()}
            />
            <Btn bg={th.bgHover} color={th.textMuted} border={th.border} onClick={handleAdminConnect} style={{ padding: "4px 10px", fontSize: 10 }}>
              ⚙
            </Btn>
          </div>
        )}
      </nav>

      <main style={{ padding: 24, maxWidth: 1100, margin: "0 auto" }}>

        {/* ═══════ DASHBOARD ═══════ */}
        {activeTab === "dashboard" && (
          <div>
            {/* Team membership banner */}
            {player && !isTeamMember && !adminMode && (
              <Card th={th} style={{ padding: 20, marginBottom: 20, border: `1px solid ${th.yellowBg}` }}>
                <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
                  <span style={{ fontSize: 24 }}>🔒</span>
                  <div style={{ flex: 1 }}>
                    <div style={{ fontWeight: 700, fontSize: 13, marginBottom: 4, color: th.yellow }}>
                      {lang === "fr" ? "Accès restreint" : "Restricted access"}
                    </div>
                    <div style={{ fontSize: 12, color: th.textMuted, lineHeight: 1.5 }}>
                      {lang === "fr"
                        ? "Vous êtes connecté mais vous n'êtes pas membre du club ASCC Échecs sur Lichess. Rejoignez le club pour accéder aux appariements, résultats et à votre espace personnel."
                        : "You are logged in but not a member of the ASCC Chess club on Lichess. Join the club to access pairings, results and your personal space."}
                    </div>
                    <a href="https://lichess.org/team/ascc-echecs" target="_blank" rel="noopener noreferrer"
                      style={{ display: "inline-block", marginTop: 10, padding: "6px 16px", background: th.accent, color: "#fff", borderRadius: 6, fontSize: 12, fontWeight: 700, textDecoration: "none" }}>
                      {lang === "fr" ? "♟ Rejoindre le club sur Lichess" : "♟ Join the club on Lichess"}
                    </a>
                  </div>
                </div>
              </Card>
            )}

            {/* Stats */}
            <div style={{ display: "grid", gridTemplateColumns: "repeat(4, 1fr)", gap: 16, marginBottom: 24 }}>
              {[
                { label: L.registered, value: stats?.total_players || "—", accent: th.accent },
                { label: L.currentRound, value: currentRound ? `${currentRound.round_number} / 7` : "—", accent: th.green },
                { label: L.gamesPlayed, value: stats?.games_played ?? "—", accent: th.blue },
                { label: L.nextDeadline, value: currentRound?.deadline_date || "—", accent: th.yellow },
              ].map((card, i) => (
                <Card key={i} th={th} style={{ padding: "20px 18px", position: "relative" }}>
                  <div style={{ position: "absolute", top: 0, left: 0, right: 0, height: 2, background: card.accent }}></div>
                  <div style={{ fontSize: 10, color: th.textFaint, letterSpacing: "1px", marginBottom: 8, textTransform: "uppercase" }}>{card.label}</div>
                  <div style={{ fontSize: 28, fontWeight: 800, color: card.accent }}>{card.value}</div>
                </Card>
              ))}
            </div>

            {/* Progress */}
            <Card th={th} style={{ padding: 24, marginBottom: 20 }}>
              <SectionTitle color={th.textMuted}>{L.progress}</SectionTitle>
              <div style={{ marginTop: 20, display: "flex", alignItems: "center" }}>
                {[1,2,3,4,5,6,7].map((n, i) => {
                  const r = rounds.find(rd => rd.round_number === n);
                  const st = r?.status || "upcoming";
                  return (
                    <React.Fragment key={n}>
                      <div style={{
                        width: 36, height: 36, borderRadius: "50%", flexShrink: 0,
                        background: st === "done" ? th.greenBg : st === "active" ? th.accent : th.bgHover,
                        border: st === "active" ? `2px solid ${th.accent}` : `2px solid ${th.border}`,
                        display: "flex", alignItems: "center", justifyContent: "center",
                        fontSize: 13, fontWeight: 700,
                        color: st === "done" ? th.green : st === "active" ? "#fff" : th.textGhost,
                        boxShadow: st === "active" ? `0 0 20px ${th.accent}40` : "none",
                      }}>{st === "done" ? "✓" : n}</div>
                      {i < 6 && <div style={{ flex: 1, height: 2, margin: "0 4px", background: st === "done" ? `${th.green}40` : th.borderLight }}></div>}
                    </React.Fragment>
                  );
                })}
              </div>
            </Card>

            {/* Calendar */}
            <Card th={th} style={{ padding: 24, marginBottom: 20 }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 16, flexWrap: "wrap", gap: 8 }}>
                <SectionTitle color={th.textMuted}>{L.calendar}</SectionTitle>
                <div style={{ display: "flex", gap: 8 }}>
                  <span style={{ fontSize: 11, padding: "5px 12px", background: th.bgHover, border: `1px solid ${th.border}`, borderRadius: 6, color: th.text, cursor: "pointer" }}>📅 🇫🇷 iCal FR</span>
                  <span style={{ fontSize: 11, padding: "5px 12px", background: th.bgHover, border: `1px solid ${th.border}`, borderRadius: 6, color: th.text, cursor: "pointer" }}>📅 🇬🇧 iCal EN</span>
                </div>
              </div>
              <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 12 }}>
                <thead>
                  <tr>
                    {[L.round, L.pairingsDate, L.deadlineDate, L.resultsDate, L.statusCol].map(h => (
                      <th key={h} style={{ padding: "10px 14px", textAlign: "left", fontSize: 10, color: th.textFaint, letterSpacing: "1px", textTransform: "uppercase", borderBottom: `1px solid ${th.border}`, fontWeight: 700 }}>{h}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {rounds.map(r => (
                    <tr key={r.round_number} style={{ borderBottom: `1px solid ${th.borderLight}`, background: r.status === "active" ? th.accentBg : "transparent" }}>
                      <td style={{ padding: "10px 14px", fontWeight: 700 }}>
                        <span style={{ display: "inline-block", width: 8, height: 8, borderRadius: "50%", marginRight: 8,
                          background: r.status === "done" ? th.green : r.status === "active" ? th.accent : th.textGhost,
                          boxShadow: r.status === "active" ? `0 0 8px ${th.accent}60` : "none" }}></span>
                        R{r.round_number}
                      </td>
                      <td style={{ padding: "10px 14px", color: th.textMuted }}>{r.pairings_date}</td>
                      <td style={{ padding: "10px 14px", color: r.status === "active" ? th.yellow : th.textMuted, fontWeight: r.status === "active" ? 700 : 400 }}>{r.deadline_date}</td>
                      <td style={{ padding: "10px 14px", color: th.textMuted }}>{r.results_date}</td>
                      <td style={{ padding: "10px 14px", fontSize: 10, fontWeight: 600, textTransform: "uppercase", letterSpacing: "0.5px",
                        color: r.status === "done" ? th.green : r.status === "active" ? th.accent : th.textGhost }}>
                        {r.status === "done" ? L.done : r.status === "active" ? L.inProgress : L.upcoming}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </Card>

            {/* Swiss rules */}
            <Card th={th} style={{ padding: 24 }}>
              <SectionTitle color={th.textMuted}>{L.swissRules}</SectionTitle>
              <div style={{ marginTop: 16, display: "grid", gridTemplateColumns: "1fr 1fr", gap: 16 }}>
                {[
                  { icon: "🔀", title: L.rule1t, desc: L.rule1d },
                  { icon: "🚫", title: L.rule2t, desc: L.rule2d },
                  { icon: "⚖️", title: L.rule3t, desc: L.rule3d },
                  { icon: "🎟️", title: L.rule4t, desc: L.rule4d },
                ].map((rule, i) => (
                  <div key={i} style={{ background: th.bgHover, border: `1px solid ${th.borderLight}`, borderRadius: 8, padding: 16 }}>
                    <div style={{ fontSize: 20, marginBottom: 8 }}>{rule.icon}</div>
                    <div style={{ fontWeight: 700, fontSize: 12, marginBottom: 4 }}>{rule.title}</div>
                    <div style={{ fontSize: 11, color: th.textMuted, lineHeight: 1.5 }}>{rule.desc}</div>
                  </div>
                ))}
              </div>
            </Card>
          </div>
        )}

        {/* ═══════ MY TOURNAMENT ═══════ */}
        {activeTab === "mytournament" && myTournament && (
          <div>
            {/* Profile */}
            <Card th={th} style={{ padding: 24, marginBottom: 20 }}>
              <div style={{ display: "flex", alignItems: "center", gap: 20, flexWrap: "wrap" }}>
                <div style={{ width: 64, height: 64, borderRadius: "50%", background: `linear-gradient(135deg, ${th.accent}, #4f46e5)`, display: "flex", alignItems: "center", justifyContent: "center", fontSize: 26, fontWeight: 800, color: "#fff", flexShrink: 0 }}>
                  {myTournament.player.name[0]}
                </div>
                <div style={{ flex: 1, minWidth: 200 }}>
                  <div style={{ fontSize: 20, fontWeight: 800 }}>{myTournament.player.name}</div>
                  <div style={{ fontSize: 12, color: th.textFaint }}>
                    <a href={`https://lichess.org/@/${myTournament.player.lichess_username}`} style={{ color: th.accent, textDecoration: "none" }}>
                      lichess.org/@/{myTournament.player.lichess_username}
                    </a>
                    <span style={{ margin: "0 8px", color: th.textGhost }}>•</span>
                    Elo: {myTournament.player.lichess_rating}
                  </div>
                </div>
                {[
                  { value: myTournament.score, label: L.score, color: th.green },
                  { value: myTournament.wins, label: L.wins, color: th.accent },
                  { value: myTournament.draws, label: L.draws, color: th.yellow },
                  { value: myTournament.losses, label: L.losses, color: th.red },
                ].map((s, i) => (
                  <div key={i} style={{ textAlign: "center", marginLeft: 8 }}>
                    <div style={{ fontSize: 28, fontWeight: 800, color: s.color }}>{s.value}</div>
                    <div style={{ fontSize: 9, color: th.textFaint, letterSpacing: "1px" }}>{s.label}</div>
                  </div>
                ))}
              </div>
            </Card>

            {/* Current match */}
            {myTournament.current_pairing ? (
              <Card th={th} style={{ marginBottom: 20, border: `1px solid ${th.accentBorder}` }}>
                <div style={{ padding: "10px 20px", background: `${th.accent}10`, borderBottom: `1px solid ${th.accentBorder}` }}>
                  <SectionTitle color={th.accent}>{L.currentMatch}</SectionTitle>
                </div>
                <div style={{ padding: 20 }}>
                  <div style={{ display: "flex", alignItems: "center", justifyContent: "center", gap: 30, padding: "20px 0" }}>
                    {[
                      { p: myTournament.current_pairing.white_player, label: L.whites, bg: th.whiteSquare, fg: theme === "dark" ? "#0a0a14" : "#fff" },
                      null,
                      { p: myTournament.current_pairing.black_player, label: L.blacks, bg: th.blackSquare, fg: "#fff" },
                    ].map((item, i) => item === null ? (
                      <div key={i} style={{ fontSize: 24, fontWeight: 800, color: th.textGhost, padding: "8px 20px", background: th.bgHover, borderRadius: 8, border: `1px solid ${th.border}` }}>VS</div>
                    ) : (
                      <div key={i} style={{ textAlign: "center" }}>
                        <div style={{ width: 48, height: 48, borderRadius: "50%", background: item.bg, color: item.fg, display: "flex", alignItems: "center", justifyContent: "center", fontSize: 20, fontWeight: 800, margin: "0 auto 8px", border: i === 2 ? `2px solid ${th.textGhost}` : "none" }}>
                          {item.p?.name?.[0] || "?"}
                        </div>
                        <div style={{ fontWeight: 700, fontSize: 13 }}>{item.p?.name || "—"}</div>
                        <div style={{ fontSize: 11, color: th.textMuted }}>{item.label} • {item.p?.lichess_rating || "?"}</div>
                      </div>
                    ))}
                  </div>

                  {/* OTB + URL */}
                  <div style={{ background: th.bgHover, border: `1px solid ${th.borderLight}`, borderRadius: 8, padding: 16, marginTop: 12, marginBottom: 16 }}>
                    <label style={{ display: "flex", alignItems: "center", gap: 10, cursor: "pointer", fontSize: 12, fontWeight: 600 }}>
                      <input type="checkbox" checked={isOtb} onChange={() => setIsOtb(!isOtb)} style={{ width: 18, height: 18, accentColor: th.accent, cursor: "pointer" }} />
                      🏠 {L.otb}
                    </label>
                    {!isOtb && (
                      <div style={{ marginTop: 12 }}>
                        <label style={{ fontSize: 11, color: th.textFaint, marginBottom: 4, display: "block" }}>🌐 {L.gameUrl}</label>
                        <input type="text" value={gameUrl} onChange={e => setGameUrl(e.target.value)} placeholder={L.gameUrlPlaceholder} style={input} />
                      </div>
                    )}
                  </div>

                  <div style={{ display: "flex", gap: 8, justifyContent: "center" }}>
                    <Btn bg={th.greenBg} color={th.green} border={`${th.green}30`} onClick={() => handleSubmitResult(
                      myTournament.current_pairing.white_player?.lichess_username === player?.lichess_username ? "1-0" : "0-1"
                    )}>✓ {L.iWon}</Btn>
                    <Btn bg={th.yellowBg} color={th.yellow} border={`${th.yellow}30`} onClick={() => handleSubmitResult("½-½")}>½ {L.draw}</Btn>
                    <Btn bg={th.redBg} color={th.red} border={`${th.red}30`} onClick={() => handleSubmitResult(
                      myTournament.current_pairing.white_player?.lichess_username === player?.lichess_username ? "0-1" : "1-0"
                    )}>✗ {L.iLost}</Btn>
                  </div>
                </div>
              </Card>
            ) : (
              <Card th={th} style={{ padding: 24, marginBottom: 20, textAlign: "center" }}>
                <div style={{ color: th.textFaint, fontSize: 13 }}>{L.noCurrentMatch}</div>
              </Card>
            )}

            {/* History */}
            <Card th={th} style={{ marginBottom: 20 }}>
              <div style={{ padding: "16px 20px", borderBottom: `1px solid ${th.border}` }}>
                <SectionTitle color={th.textMuted}>{L.history}</SectionTitle>
              </div>
              {myTournament.history.map((game, i) => {
                const won = (game.result === "1-0" && game.color === "white") || (game.result === "0-1" && game.color === "black");
                const draw = game.result === "½-½";
                const pending = !game.result;
                return (
                  <div key={i} style={{ display: "flex", alignItems: "center", padding: "14px 20px", borderBottom: `1px solid ${th.borderLight}`, background: i % 2 === 0 ? "transparent" : th.bgHover }}>
                    <div style={{ width: 36, height: 36, borderRadius: 8, background: pending ? th.blueBg : won ? th.greenBg : draw ? th.yellowBg : th.redBg, color: pending ? th.blue : won ? th.green : draw ? th.yellow : th.red, display: "flex", alignItems: "center", justifyContent: "center", fontSize: 14, fontWeight: 800, flexShrink: 0 }}>
                      {pending ? "?" : won ? "W" : draw ? "D" : "L"}
                    </div>
                    <div style={{ marginLeft: 14, flex: 1 }}>
                      <div style={{ fontWeight: 600, fontSize: 13 }}>
                        {L.vs} <a href={`https://lichess.org/@/${game.opponent_lichess}`} target="_blank" rel="noopener noreferrer" style={{ color: th.text, textDecoration: "none", fontWeight: 600 }}>{game.opponent_name}</a>
                        <span style={{ color: th.textFaint, fontWeight: 400, marginLeft: 8, fontSize: 11 }}>({game.opponent_rating})</span>
                      </div>
                      <div style={{ fontSize: 11, color: th.textFaint, marginTop: 2 }}>
                        R{game.round_number} • {game.color === "white" ? `⬜ ${L.whites}` : `⬛ ${L.blacks}`} • {game.is_otb ? `🏠 ${L.otbMode}` : `🌐 ${L.lichessMode}`}
                        {game.game_url && <a href={game.game_url} style={{ marginLeft: 6, color: th.accent, textDecoration: "none", fontSize: 10 }}>🔗</a>}
                      </div>
                    </div>
                    <div style={{ fontWeight: 800, fontSize: 16, color: pending ? th.textGhost : won ? th.green : draw ? th.yellow : th.red }}>
                      {pending ? "—" : game.result}
                    </div>
                  </div>
                );
              })}
            </Card>

            {/* Color balance */}
            <Card th={th} style={{ padding: 20 }}>
              <SectionTitle color={th.textMuted}>{L.colorBalance}</SectionTitle>
              <div style={{ display: "flex", gap: 20, marginTop: 16, justifyContent: "center" }}>
                {[
                  { count: myTournament.whites_count, label: L.whites, bg: th.whiteSquare, fg: theme === "dark" ? "#0a0a14" : "#fff" },
                  { count: myTournament.blacks_count, label: L.blacks, bg: th.blackSquare, fg: "#fff" },
                ].map((c, i) => (
                  <div key={i} style={{ textAlign: "center" }}>
                    <div style={{ width: 44, height: 44, borderRadius: 8, background: c.bg, color: c.fg, display: "flex", alignItems: "center", justifyContent: "center", fontSize: 20, fontWeight: 800, margin: "0 auto 6px", border: i === 1 ? `2px solid ${th.textGhost}` : "none" }}>{c.count}</div>
                    <div style={{ fontSize: 10, color: th.textMuted }}>{c.label}</div>
                  </div>
                ))}
              </div>
            </Card>
          </div>
        )}

        {/* ═══════ PAIRINGS ═══════ */}
        {activeTab === "pairings" && (
          <div>
            <div style={{ display: "flex", gap: 6, marginBottom: 24, flexWrap: "wrap" }}>
              {[1,2,3,4,5,6,7].map(n => {
                const r = rounds.find(rd => rd.round_number === n);
                const st = r?.status || "upcoming";
                return (
                  <button key={n} onClick={() => setSelectedRound(n)} style={{
                    background: selectedRound === n ? th.accent : st === "done" ? th.greenBg : th.bgHover,
                    border: selectedRound === n ? `1px solid ${th.accent}` : `1px solid ${th.border}`,
                    color: selectedRound === n ? "#fff" : st === "done" ? th.green : th.textFaint,
                    padding: "8px 16px", borderRadius: 8, cursor: "pointer", fontSize: 12, fontWeight: 700, fontFamily: "inherit",
                  }}>R{n} {st === "done" && "✓"}</button>
                );
              })}
            </div>
            <Card th={th}>
              <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 13 }}>
                <thead>
                  <tr style={{ background: th.bgAlt }}>
                    {[L.board, L.white, "", L.black, L.result, L.statusCol].map(h => (
                      <th key={h} style={{ padding: "14px 16px", textAlign: "left", fontSize: 10, color: th.textFaint, letterSpacing: "1px", textTransform: "uppercase", borderBottom: `1px solid ${th.border}`, fontWeight: 700 }}>{h}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {(selectedRoundData?.pairings || []).map((p, i) => {
                    const isMe = player && (p.white_player?.lichess_username === player.lichess_username || p.black_player?.lichess_username === player.lichess_username);
                    return (
                      <tr key={p.id} style={{ borderBottom: `1px solid ${th.borderLight}`, background: isMe ? th.accentBg : i % 2 === 0 ? "transparent" : th.bgHover, borderLeft: isMe ? `3px solid ${th.accent}` : "3px solid transparent" }}>
                        <td style={{ padding: "14px 16px", color: th.textFaint, fontWeight: 700 }}>{p.board_number}</td>
                        <td style={{ padding: "14px 16px" }}>
                          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                            <span style={{ width: 14, height: 14, borderRadius: 3, background: th.whiteSquare, flexShrink: 0 }}></span>
                            <a href={`https://lichess.org/@/${p.white_player?.lichess_username}`} target="_blank" rel="noopener noreferrer" style={{ fontWeight: p.white_player?.lichess_username === player?.lichess_username ? 800 : 600, color: p.white_player?.lichess_username === player?.lichess_username ? th.accent : th.text, textDecoration: "none" }}>
                              {p.white_player?.name || "?"}
                            </a>
                          </div>
                        </td>
                        <td style={{ padding: "14px 4px", color: th.textGhost, fontWeight: 800 }}>{p.black_player ? L.vs : ""}</td>
                        <td style={{ padding: "14px 16px" }}>
                          {p.black_player ? (
                            <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                              <span style={{ width: 14, height: 14, borderRadius: 3, background: th.blackSquare, border: `1px solid ${th.textGhost}`, flexShrink: 0 }}></span>
                              <a href={`https://lichess.org/@/${p.black_player.lichess_username}`} target="_blank" rel="noopener noreferrer" style={{ fontWeight: 600, color: th.text, textDecoration: "none" }}>{p.black_player.name}</a>
                            </div>
                          ) : <span style={{ color: th.textFaint, fontStyle: "italic" }}>— {L.exempt.toLowerCase()} —</span>}
                        </td>
                        <td style={{ padding: "14px 16px" }}>
                          <span style={{ fontWeight: 800, fontSize: 15, color: p.result === "bye" ? th.textMuted : p.result?.includes("F") ? th.red : p.result ? th.text : th.textGhost }}>
                            {p.result === "bye" ? "1-0 (bye)" : p.result || "—"}
                          </span>
                          {p.game_url && <a href={p.game_url} style={{ marginLeft: 8, color: th.accent, fontSize: 10, textDecoration: "none" }}>🔗</a>}
                        </td>
                        <td style={{ padding: "14px 16px" }}><StatusBadge status={p.status} L={L} th={th} /></td>
                      </tr>
                    );
                  })}
                  {(!selectedRoundData?.pairings || selectedRoundData.pairings.length === 0) && (
                    <tr><td colSpan={6} style={{ padding: 30, textAlign: "center", color: th.textFaint, fontSize: 12 }}>
                      {L.upcoming}
                    </td></tr>
                  )}
                </tbody>
              </table>
            </Card>
          </div>
        )}

        {/* ═══════ STANDINGS ═══════ */}
        {activeTab === "standings" && (
          <div>
            {/* Admin toggle */}
            {adminMode && (
              <div style={{ marginBottom: 20, display: "flex", alignItems: "center", gap: 12 }}>
                <label style={{ display: "flex", alignItems: "center", gap: 10, cursor: "pointer", fontSize: 12, fontWeight: 600, padding: "10px 16px", background: th.bgCard, border: `1px solid ${th.border}`, borderRadius: 8 }}>
                  <input type="checkbox" checked={tournamentSettings?.show_standings || false} onChange={handleToggleStandings} style={{ width: 18, height: 18, accentColor: th.accent, cursor: "pointer" }} />
                  👁 {L.showStandings}
                </label>
                {tournamentSettings?.show_standings && <span style={{ fontSize: 11, color: th.green }}>✓ {L.standings} visible</span>}
                {!tournamentSettings?.show_standings && <span style={{ fontSize: 11, color: th.yellow }}>⚠ {L.standings} hidden</span>}
              </div>
            )}

            {standings?.visible ? (
              <Card th={th}>
                <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 13 }}>
                  <thead>
                    <tr style={{ background: th.bgAlt }}>
                      {["#", L.player, L.score, L.wins, L.buchholz, L.performance, L.gamesPlayedShort].map(h => (
                        <th key={h} style={{ padding: "14px 16px", textAlign: h === L.player ? "left" : "center", fontSize: 10, color: th.textFaint, letterSpacing: "1px", textTransform: "uppercase", borderBottom: `1px solid ${th.border}`, fontWeight: 700 }}>{h}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {(standings?.standings || []).map((row, i) => {
                      const isMe = player && row.player.lichess_username === player.lichess_username;
                      return (
                        <tr key={row.player.id} style={{
                          borderBottom: `1px solid ${th.borderLight}`,
                          background: isMe ? th.accentBg : i % 2 === 0 ? "transparent" : th.bgHover,
                          borderLeft: isMe ? `3px solid ${th.accent}` : "3px solid transparent",
                        }}>
                          <td style={{ padding: "14px 16px", textAlign: "center" }}>
                            <span style={{
                              fontWeight: 800, fontSize: 16,
                              color: row.rank === 1 ? "#fbbf24" : row.rank === 2 ? "#94a3b8" : row.rank === 3 ? "#b45309" : th.textFaint,
                            }}>
                              {row.rank <= 3 ? ["🥇","🥈","🥉"][row.rank - 1] : row.rank}
                            </span>
                          </td>
                          <td style={{ padding: "14px 16px" }}>
                            <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                              <div style={{ width: 32, height: 32, borderRadius: "50%", background: `hsl(${row.player.id * 36}, 40%, ${theme === "dark" ? 25 : 65}%)`, display: "flex", alignItems: "center", justifyContent: "center", fontSize: 13, fontWeight: 700, flexShrink: 0, color: "#fff" }}>
                                {row.player.name[0]}
                              </div>
                              <div>
                                <a href={`https://lichess.org/@/${row.player.lichess_username}`} target="_blank" rel="noopener noreferrer" style={{ fontWeight: isMe ? 800 : 600, color: isMe ? th.accent : th.text, textDecoration: "none" }}>
                                  {row.player.name} {isMe && <span style={{ fontSize: 10, color: `${th.accent}80` }}>({L.you})</span>}
                                </a>
                                <div style={{ fontSize: 10, color: th.textFaint }}>{row.player.lichess_rating} Elo</div>
                              </div>
                            </div>
                          </td>
                          <td style={{ padding: "14px 16px", textAlign: "center" }}>
                            <span style={{ fontSize: 20, fontWeight: 800, color: row.score >= row.games_played * 0.7 ? th.green : row.score >= row.games_played * 0.4 ? th.yellow : th.red }}>
                              {row.score}
                            </span>
                          </td>
                          <td style={{ padding: "14px 16px", textAlign: "center", fontWeight: 700, color: th.green }}>{row.wins}</td>
                          <td style={{ padding: "14px 16px", textAlign: "center" }}>
                            <span style={{ fontWeight: 600, color: th.textMuted }}>{row.buchholz.toFixed(1)}</span>
                          </td>
                          <td style={{ padding: "14px 16px", textAlign: "center" }}>
                            <span style={{
                              fontWeight: 700,
                              color: row.performance > row.player.lichess_rating ? th.green : row.performance < row.player.lichess_rating ? th.red : th.textMuted,
                            }}>
                              {row.performance}
                              {row.performance > row.player.lichess_rating && <span style={{ fontSize: 10 }}> ↑</span>}
                              {row.performance < row.player.lichess_rating && <span style={{ fontSize: 10 }}> ↓</span>}
                            </span>
                          </td>
                          <td style={{ padding: "14px 16px", textAlign: "center", color: th.textFaint }}>{row.games_played}</td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </Card>
            ) : (
              <Card th={th} style={{ padding: 40, textAlign: "center" }}>
                <div style={{ fontSize: 40, marginBottom: 16 }}>🏆</div>
                <div style={{ color: th.textFaint, fontSize: 13 }}>{L.standingsHidden}</div>
              </Card>
            )}
          </div>
        )}

        {/* ═══════ PLAYERS ═══════ */}
        {activeTab === "players" && (
          <div>
            <div style={{ marginBottom: 20, display: "flex", gap: 12, alignItems: "center" }}>
              <div style={{ position: "relative", flex: 1, maxWidth: 360 }}>
                <input type="text" placeholder={L.searchPlayer} value={playerSearch} onChange={e => setPlayerSearch(e.target.value)} style={{ ...input, paddingLeft: 36 }} />
                <span style={{ position: "absolute", left: 12, top: "50%", transform: "translateY(-50%)", color: th.textFaint, fontSize: 14 }}>🔍</span>
              </div>
              <div style={{ fontSize: 12, color: th.textFaint }}>{filteredPlayers.length} {filteredPlayers.length > 1 ? L.players_label : L.player}</div>
            </div>
            <Card th={th}>
              <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 13 }}>
                <thead>
                  <tr style={{ background: th.bgAlt }}>
                    {["#", L.player, L.eloLichess, L.email, L.joinedOn, L.statusLabel].map(h => (
                      <th key={h} style={{ padding: "14px 16px", textAlign: "left", fontSize: 10, color: th.textFaint, letterSpacing: "1px", textTransform: "uppercase", borderBottom: `1px solid ${th.border}`, fontWeight: 700 }}>{h}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {filteredPlayers.map((p, i) => {
                    const isMe = player && p.lichess_username === player.lichess_username;
                    const isExpanded = expandedPlayerId === p.id;
                    return (
                      <React.Fragment key={p.id}>
                        <tr
                          onClick={() => handleExpandPlayer(p.id)}
                          style={{
                            borderBottom: isExpanded ? "none" : `1px solid ${th.borderLight}`,
                            background: isMe ? th.accentBg : i % 2 === 0 ? "transparent" : th.bgHover,
                            borderLeft: isMe ? `3px solid ${th.accent}` : "3px solid transparent",
                            cursor: "pointer",
                          }}>
                          <td style={{ padding: "14px 16px", color: th.textFaint, fontWeight: 700 }}>{i + 1}</td>
                          <td style={{ padding: "14px 16px" }}>
                            <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                              <div style={{ width: 32, height: 32, borderRadius: "50%", background: `hsl(${p.id * 36}, 40%, ${theme === "dark" ? 25 : 65}%)`, display: "flex", alignItems: "center", justifyContent: "center", fontSize: 13, fontWeight: 700, flexShrink: 0, color: "#fff" }}>{p.name[0]}</div>
                              <div>
                                <div style={{ fontWeight: isMe ? 800 : 600, color: isMe ? th.accent : th.text }}>
                                  {p.name} {isMe && <span style={{ fontSize: 10, color: `${th.accent}80` }}>({L.you})</span>}
                                  <span style={{ marginLeft: 6, fontSize: 10, color: th.textGhost }}>{isExpanded ? "▲" : "▼"}</span>
                                </div>
                                <a href={`https://lichess.org/@/${p.lichess_username}`} target="_blank" rel="noopener noreferrer" onClick={e => e.stopPropagation()} style={{ fontSize: 10, color: th.textFaint, textDecoration: "none" }}>lichess.org/@/{p.lichess_username} ↗</a>
                              </div>
                            </div>
                          </td>
                          <td style={{ padding: "14px 16px", color: th.textMuted, fontWeight: 600 }}>{p.lichess_rating}</td>
                          <td style={{ padding: "14px 16px", color: th.textFaint, fontSize: 11 }}>{p.email || "—"}</td>
                          <td style={{ padding: "14px 16px", color: th.textFaint, fontSize: 12 }}>
                            {new Date(p.joined_at).toLocaleDateString(lang === "fr" ? "fr-FR" : "en-GB", { day: "numeric", month: "short" })}
                          </td>
                          <td style={{ padding: "14px 16px" }}>
                            <span style={{ background: p.is_active ? th.greenBg : th.yellowBg, color: p.is_active ? th.green : th.yellow, padding: "2px 8px", borderRadius: 20, fontSize: 10, fontWeight: 600, textTransform: "uppercase" }}>
                              {p.is_active ? L.active : L.absent}
                            </span>
                          </td>
                        </tr>

                        {/* ── Expanded row: tournament card + admin edit ── */}
                        {isExpanded && (
                          <tr>
                            <td colSpan={6} style={{ padding: 0, borderBottom: `1px solid ${th.borderLight}` }}>
                              <div style={{ padding: "16px 20px", background: `${th.accent}05`, borderTop: `1px solid ${th.accentBorder}` }}>

                                {/* Admin edit form */}
                                {adminMode && (
                                  <div style={{ marginBottom: 16, padding: 16, background: th.bgCard, border: `1px solid ${th.borderLight}`, borderRadius: 8 }}>
                                    {editingPlayer === p.id ? (
                                      <div>
                                        <div style={{ fontSize: 11, fontWeight: 700, color: th.blue, marginBottom: 10, textTransform: "uppercase", letterSpacing: "1px" }}>
                                          ✏️ {lang === "fr" ? "Modifier le joueur" : "Edit player"}
                                        </div>
                                        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 8, marginBottom: 10 }}>
                                          <div>
                                            <label style={{ fontSize: 10, color: th.textFaint, display: "block", marginBottom: 2 }}>{lang === "fr" ? "Nom" : "Name"}</label>
                                            <input value={editForm.name} onChange={e => setEditForm({ ...editForm, name: e.target.value })} style={input} />
                                          </div>
                                          <div>
                                            <label style={{ fontSize: 10, color: th.textFaint, display: "block", marginBottom: 2 }}>Lichess</label>
                                            <input value={editForm.lichess_username} onChange={e => setEditForm({ ...editForm, lichess_username: e.target.value })} style={input} />
                                          </div>
                                          <div>
                                            <label style={{ fontSize: 10, color: th.textFaint, display: "block", marginBottom: 2 }}>{L.email}</label>
                                            <input value={editForm.email} onChange={e => setEditForm({ ...editForm, email: e.target.value })} style={input} />
                                          </div>
                                        </div>
                                        <div style={{ display: "flex", gap: 8 }}>
                                          <Btn bg={th.green} color="#fff" border={th.green} onClick={() => handleSaveEdit(p.id)} style={{ fontSize: 11, padding: "6px 16px" }}>
                                            ✓ {lang === "fr" ? "Enregistrer" : "Save"}
                                          </Btn>
                                          <Btn bg={th.bgHover} color={th.textMuted} border={th.border} onClick={() => setEditingPlayer(null)} style={{ fontSize: 11, padding: "6px 16px" }}>
                                            {lang === "fr" ? "Annuler" : "Cancel"}
                                          </Btn>
                                        </div>
                                      </div>
                                    ) : (
                                      <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
                                        <Btn bg={th.bgHover} color={th.blue} border={`${th.blue}30`} onClick={() => handleStartEdit(p)} style={{ fontSize: 11, padding: "6px 12px" }}>
                                          ✏️ {lang === "fr" ? "Modifier" : "Edit"}
                                        </Btn>
                                        <Btn bg={p.is_active ? th.yellowBg : th.greenBg} color={p.is_active ? th.yellow : th.green} border={p.is_active ? `${th.yellow}30` : `${th.green}30`} onClick={() => handleToggleActive(p.id)} style={{ fontSize: 11, padding: "6px 12px" }}>
                                          {p.is_active ? `⏸ ${lang === "fr" ? "Marquer absent" : "Mark absent"}` : `▶ ${lang === "fr" ? "Réactiver" : "Reactivate"}`}
                                        </Btn>
                                      </div>
                                    )}
                                  </div>
                                )}

                                {/* Tournament card: match history */}
                                {playerCard && playerCard.player.id === p.id ? (
                                  <div>
                                    {/* Stats summary */}
                                    <div style={{ display: "flex", gap: 16, marginBottom: 12 }}>
                                      {[
                                        { label: L.score, value: playerCard.score, color: th.accent },
                                        { label: L.wins, value: playerCard.wins, color: th.green },
                                        { label: L.draws, value: playerCard.draws, color: th.yellow },
                                        { label: L.losses, value: playerCard.losses, color: th.red },
                                      ].map((s, j) => (
                                        <div key={j} style={{ textAlign: "center", padding: "8px 14px", background: th.bgCard, border: `1px solid ${th.borderLight}`, borderRadius: 8 }}>
                                          <div style={{ fontSize: 20, fontWeight: 800, color: s.color }}>{s.value}</div>
                                          <div style={{ fontSize: 9, color: th.textFaint, letterSpacing: "1px" }}>{s.label}</div>
                                        </div>
                                      ))}
                                    </div>

                                    {/* Match list */}
                                    {playerCard.history.length > 0 ? playerCard.history.map((game, j) => {
                                      const won = (game.result === "1-0" && game.color === "white") || (game.result === "0-1" && game.color === "black") || (game.result === "1-0 F" && game.color === "white") || (game.result === "0-1 F" && game.color === "black");
                                      const draw = game.result === "½-½";
                                      const pending = !game.result;
                                      const forfeit = game.result?.includes("F");
                                      return (
                                        <div key={j} style={{ display: "flex", alignItems: "center", padding: "8px 12px", borderRadius: 6, marginBottom: 4, background: th.bgCard, border: `1px solid ${th.borderLight}` }}>
                                          <div style={{
                                            width: 28, height: 28, borderRadius: 6, flexShrink: 0, display: "flex", alignItems: "center", justifyContent: "center", fontSize: 12, fontWeight: 800,
                                            background: pending ? th.blueBg : won ? th.greenBg : draw ? th.yellowBg : th.redBg,
                                            color: pending ? th.blue : won ? th.green : draw ? th.yellow : th.red,
                                          }}>{pending ? "?" : won ? "W" : draw ? "D" : "L"}</div>
                                          <div style={{ marginLeft: 10, flex: 1, fontSize: 12 }}>
                                            <span style={{ color: th.textFaint }}>R{game.round_number}</span>
                                            <span style={{ margin: "0 6px", color: th.textGhost }}>•</span>
                                            <span>{game.color === "white" ? "⬜" : "⬛"}</span>
                                            <span style={{ margin: "0 6px" }}>{L.vs}</span>
                                            <a href={`https://lichess.org/@/${game.opponent_lichess}`} target="_blank" rel="noopener noreferrer" onClick={e => e.stopPropagation()} style={{ color: th.text, textDecoration: "none", fontWeight: 600 }}>{game.opponent_name}</a>
                                            <span style={{ color: th.textFaint, marginLeft: 4, fontSize: 10 }}>({game.opponent_rating})</span>
                                            {game.game_url && <a href={game.game_url} target="_blank" rel="noopener noreferrer" onClick={e => e.stopPropagation()} style={{ marginLeft: 6, color: th.accent, fontSize: 10, textDecoration: "none" }}>🔗</a>}
                                          </div>
                                          <div style={{ fontWeight: 800, fontSize: 13, color: forfeit ? th.red : pending ? th.textGhost : won ? th.green : draw ? th.yellow : th.red }}>
                                            {pending ? "—" : game.result}
                                          </div>
                                        </div>
                                      );
                                    }) : (
                                      <div style={{ textAlign: "center", padding: 12, color: th.textFaint, fontSize: 12 }}>
                                        {lang === "fr" ? "Aucune partie jouée" : "No games played"}
                                      </div>
                                    )}
                                  </div>
                                ) : expandedPlayerId === p.id ? (
                                  <div style={{ textAlign: "center", padding: 16, color: th.textFaint, fontSize: 12 }}>
                                    {lang === "fr" ? "Chargement..." : "Loading..."}
                                  </div>
                                ) : null}
                              </div>
                            </td>
                          </tr>
                        )}
                      </React.Fragment>
                    );
                  })}
                </tbody>
              </table>
            </Card>
          </div>
        )}

        {/* ═══════ ADMIN ═══════ */}
        {activeTab === "admin" && adminMode && (
          <div>
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 20 }}>
              {/* Pending + Override */}
              <div>
                <Card th={th} style={{ padding: 20, marginBottom: 20 }}>
                  <SectionTitle color={th.yellow}>⚠ {L.pendingValidation}</SectionTitle>
                  <div style={{ marginTop: 16 }}>
                    {pendingResults.map(p => (
                      <div key={p.id} style={{ background: th.bgHover, border: `1px solid ${th.borderLight}`, borderRadius: 8, padding: 16, marginBottom: 10 }}>
                        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                          <div>
                            <span style={{ fontWeight: 600 }}>{p.white_player?.name}</span>
                            <span style={{ color: th.textFaint, margin: "0 8px" }}>{L.vs}</span>
                            <span style={{ fontWeight: 600 }}>{p.black_player?.name}</span>
                          </div>
                          <span style={{ fontWeight: 800, fontSize: 16 }}>{p.result}</span>
                        </div>
                        {p.game_url && <div style={{ fontSize: 10, color: th.textFaint, marginTop: 4 }}><a href={p.game_url} style={{ color: th.accent, textDecoration: "none" }}>🔗 {p.game_url}</a></div>}
                        <div style={{ fontSize: 10, color: th.textFaint, marginTop: 4 }}>{L.submittedBy} {p.submitted_by}</div>
                        <div style={{ display: "flex", gap: 8, marginTop: 12 }}>
                          <Btn bg={th.greenBg} color={th.green} border={`${th.green}30`} onClick={() => handleValidate(p.id)} style={{ fontSize: 11, padding: "6px 16px" }}>✓ {L.validate}</Btn>
                          <Btn bg={th.redBg} color={th.red} border={`${th.red}30`} onClick={() => handleReject(p.id)} style={{ fontSize: 11, padding: "6px 16px" }}>✗ {L.reject}</Btn>
                          {p.game_url && <Btn bg={th.bgHover} color={th.textMuted} border={th.border} onClick={() => window.open(p.game_url)} style={{ fontSize: 11, padding: "6px 16px" }}>🔗 {L.checkLichess}</Btn>}
                        </div>
                      </div>
                    ))}
                    {pendingResults.length === 0 && <div style={{ color: th.textFaint, fontSize: 12, textAlign: "center", padding: 16 }}>—</div>}
                  </div>
                </Card>

                {/* Admin override */}
                <Card th={th} style={{ padding: 20 }}>
                  <SectionTitle color={th.blue}>✏️ {L.adminOverride}</SectionTitle>
                  <div style={{ marginTop: 16 }}>
                    <select value={adminPairingId} onChange={e => setAdminPairingId(e.target.value)} style={{ ...input, marginBottom: 12 }}>
                      <option value="">— Select pairing —</option>
                      {openPairings.map(p => (
                        <option key={p.id} value={p.id}>R{p.round_number}: {p.white_player?.name} vs {p.black_player?.name || "bye"}</option>
                      ))}
                    </select>
                    <div style={{ display: "flex", gap: 8, alignItems: "center", marginBottom: 12 }}>
                      <label style={{ fontSize: 11, color: th.textFaint, whiteSpace: "nowrap" }}>{L.selectWhiteResult}:</label>
                      <select value={adminResult} onChange={e => setAdminResult(e.target.value)} style={{ ...input, flex: 1 }}>
                        <option value="">—</option>
                        <optgroup label={lang === "fr" ? "Résultats" : "Results"}>
                          <option value="1-0">1-0</option>
                          <option value="½-½">½-½</option>
                          <option value="0-1">0-1</option>
                        </optgroup>
                        <optgroup label={lang === "fr" ? "Forfaits" : "Forfeits"}>
                          <option value="1-0 F">1-0 F ({lang === "fr" ? "forfait Noirs" : "Black forfeit"})</option>
                          <option value="0-1 F">0-1 F ({lang === "fr" ? "forfait Blancs" : "White forfeit"})</option>
                          <option value="0-0 F">0-0 F ({lang === "fr" ? "double forfait" : "double forfeit"})</option>
                        </optgroup>
                      </select>
                    </div>
                    <label style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 11, color: th.textFaint, marginBottom: 8 }}>
                      <input type="checkbox" checked={adminIsOtb} onChange={() => setAdminIsOtb(!adminIsOtb)} style={{ accentColor: th.accent }} /> 🏠 {L.otb}
                    </label>
                    {!adminIsOtb && <input type="text" value={adminGameUrl} onChange={e => setAdminGameUrl(e.target.value)} placeholder={L.gameUrlPlaceholder} style={{ ...input, marginBottom: 12 }} />}
                    <Btn bg={th.accent} color="#fff" border={th.accent} onClick={handleAdminResult} style={{ width: "100%" }}>{L.overrideConfirm}</Btn>
                  </div>
                </Card>
              </div>

              {/* Actions + CSV */}
              <div>
                <Card th={th} style={{ padding: 20, marginBottom: 20 }}>
                  <SectionTitle color={th.textMuted}>{L.actions}</SectionTitle>
                  <div style={{ marginTop: 16 }}>
                    {/* Standings toggle */}
                    <div style={{ marginBottom: 12, padding: "12px 16px", background: th.bgHover, border: `1px solid ${th.borderLight}`, borderRadius: 8 }}>
                      <label style={{ display: "flex", alignItems: "center", gap: 10, cursor: "pointer", fontSize: 12, fontWeight: 600 }}>
                        <input type="checkbox" checked={tournamentSettings?.show_standings || false} onChange={handleToggleStandings} style={{ width: 18, height: 18, accentColor: th.accent, cursor: "pointer" }} />
                        🏆 {L.showStandings}
                      </label>
                    </div>
                    <Btn bg={th.bgHover} color={th.text} border={th.borderLight} onClick={handleInitRounds} style={{ width: "100%", marginBottom: 8, textAlign: "left", display: "flex", alignItems: "center", gap: 12 }}>
                      <span style={{ fontSize: 18 }}>📋</span>
                      <div><div>{L.initRounds}</div><div style={{ fontSize: 10, color: th.textFaint, fontWeight: 400 }}>{L.initRoundsDesc}</div></div>
                    </Btn>
                    {[1,2,3,4,5,6,7].map(n => {
                      const r = rounds.find(rd => rd.round_number === n);
                      if (!r) return null;
                      const hasPairings = r.pairings && r.pairings.length > 0;
                      return (
                        <div key={n} style={{ display: "flex", gap: 6, marginBottom: 6 }}>
                          <Btn bg={th.bgHover} color={th.text} border={th.borderLight} onClick={() => handleGeneratePairings(n)} disabled={hasPairings} style={{ flex: 1, fontSize: 11, padding: "6px 12px" }}>
                            ⚔ R{n} {L.generatePairings}
                          </Btn>
                          {r.status === "active" && (
                            <>
                              <Btn bg={th.blueBg} color={th.blue} border={`${th.blue}30`} onClick={() => handleImportLichess(n)} style={{ fontSize: 11, padding: "6px 10px" }}>🔄</Btn>
                              <Btn bg={th.greenBg} color={th.green} border={`${th.green}30`} onClick={() => handleCloseRound(n)} style={{ fontSize: 11, padding: "6px 10px" }}>✓</Btn>
                            </>
                          )}
                        </div>
                      );
                    })}
                  </div>
                </Card>

                {/* CSV Import */}
                <Card th={th} style={{ padding: 20 }}>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                    <SectionTitle color={th.textMuted}>📁 {L.importCsv}</SectionTitle>
                    <button onClick={() => setShowCsvImport(!showCsvImport)} style={{ background: "none", border: "none", color: th.accent, cursor: "pointer", fontSize: 12, fontFamily: "inherit", fontWeight: 600 }}>
                      {showCsvImport ? "▲" : "▼"}
                    </button>
                  </div>
                  <div style={{ fontSize: 11, color: th.textFaint, marginTop: 4 }}>{L.importCsvDesc}</div>
                  {showCsvImport && (
                    <div style={{ marginTop: 12 }}>
                      {/* File picker */}
                      <div style={{ marginBottom: 12 }}>
                        <label style={{ display: "inline-flex", alignItems: "center", gap: 8, padding: "8px 16px", background: th.bgHover, border: `1px solid ${th.borderLight}`, borderRadius: 8, cursor: "pointer", fontSize: 12, fontWeight: 600, color: th.text }}>
                          📎 {lang === "fr" ? "Charger un fichier CSV" : "Load CSV file"}
                          <input type="file" accept=".csv,.txt" style={{ display: "none" }} onChange={e => {
                            const file = e.target.files[0];
                            if (file) {
                              const reader = new FileReader();
                              reader.onload = (ev) => setCsvContent(ev.target.result);
                              reader.readAsText(file);
                            }
                          }} />
                        </label>
                      </div>
                      {/* Or paste */}
                      <div style={{ fontSize: 10, color: th.textFaint, marginBottom: 6 }}>
                        {lang === "fr" ? "Ou coller le contenu CSV ci-dessous :" : "Or paste CSV content below:"}
                      </div>
                      <textarea value={csvContent} onChange={e => setCsvContent(e.target.value)}
                        placeholder={"name,lichess_username,email\nJean Dupont,JeanD34,jean@cirad.fr"}
                        rows={6} style={{ ...input, resize: "vertical", lineHeight: 1.6 }} />
                      {csvContent && (
                        <div style={{ fontSize: 10, color: th.textMuted, marginTop: 4 }}>
                          {csvContent.trim().split("\n").length - 1} {lang === "fr" ? "joueur(s) détecté(s)" : "player(s) detected"}
                        </div>
                      )}
                      <Btn bg={th.accent} color="#fff" border={th.accent} onClick={handleImportCsv} disabled={!csvContent.trim()} style={{ marginTop: 10, width: "100%" }}>📤 Importer</Btn>
                    </div>
                  )}
                </Card>
              </div>
            </div>
          </div>
        )}
      </main>

      <footer style={{ padding: "16px 24px", borderTop: `1px solid ${th.border}`, textAlign: "center", fontSize: 10, color: th.textGhost, letterSpacing: "1px" }}>
        CIRAD CHESS OPEN 2026 • {L.poweredBy} LICHESS API • SYSTÈME SUISSE FIDE
      </footer>
    </div>
  );
}
