import { type FormEvent, useEffect, useMemo, useState } from "react";
import { createRoot } from "react-dom/client";
import "./styles.css";

type Tournament = {
  id: string;
  name: string;
  slug: string;
  description: string;
  game: string;
  status: string;
  format: string;
  default_series_format: "bo1" | "bo3" | "bo5";
  season_id: string | null;
  max_participants: number;
};

type Team = {
  id: string;
  name: string;
  tag: string;
  rating: number;
};

type Reschedule = {
  id: string;
  match_id: string;
  requested_by_team_id: string;
  proposed_at: string;
  reason: string;
  status: string;
  resolution_note: string | null;
};

type Match = {
  id: string;
  number: number;
  round_number: number;
  bracket_stage: string;
  series_format: "bo1" | "bo3" | "bo5";
  participant_a_id: string | null;
  participant_b_id: string | null;
  participant_a_name?: string | null;
  participant_a_tag?: string | null;
  participant_b_name?: string | null;
  participant_b_tag?: string | null;
  winner_id: string | null;
  score_a: number | null;
  score_b: number | null;
  status: string;
  scheduled_at: string | null;
  check_in_opens_at: string | null;
  check_in_deadline: string | null;
  participant_a_checked_in: boolean;
  participant_b_checked_in: boolean;
  technical_reason: string | null;
  veto_actions?: number;
  map_count?: number;
  completed_map_count?: number;
  attention?: string;
  pending_reschedule?: Reschedule | null;
};

type MatchMap = {
  id: string;
  match_id: string;
  map_number: number;
  map_name: string;
  picked_by_team_id: string | null;
  winner_id: string | null;
  score_a: number | null;
  score_b: number | null;
  status: string;
};

type VetoAction = {
  id: string;
  match_id: string;
  sequence: number;
  team_id: string | null;
  action: string;
  map_name: string;
};

type MapPoolEntry = {
  id: string;
  tournament_id: string;
  map_name: string;
  sort_order: number;
  enabled: boolean;
};

type Summary = {
  total_matches: number;
  completed_matches: number;
  scheduled_matches: number;
  unscheduled_matches: number;
  ready_matches: number;
  needs_attention: number;
  pending_reschedules: number;
};

type Operations = {
  tournament: Tournament;
  teams: Team[];
  matches: Match[];
  summary: Summary;
};

type Session = {
  user: { id: string; display_name: string; role: string; rating: number };
  identities: Array<{ id: string; platform: string; username: string | null }>;
};

type Standing = {
  position: number;
  participant_id: string;
  name: string;
  played: number;
  wins: number;
  draws: number;
  losses: number;
  score_difference: number;
  points: number;
};

type PublicTournament = Tournament & {
  registrations: number;
  matches: Match[];
  standings: Standing[];
};

type ViewName = "overview" | "matches" | "schedule" | "maps";
type ActionRunner = (label: string, action: () => Promise<unknown>) => Promise<void>;

const stageNames: Record<string, string> = {
  winners: "Верхняя сетка",
  losers: "Нижняя сетка",
  grand_final: "Гранд-финал",
  reset_final: "Reset-финал",
  round_robin: "Круговой этап",
};

const attentionLabels: Record<string, string> = {
  dispute: "Нужен судья",
  reschedule: "Запрос переноса",
  late_check_in: "Просрочен check-in",
  unscheduled: "Нет расписания",
  veto_pending: "Не завершён veto",
  ready: "Обе команды готовы",
  scheduled: "По расписанию",
  completed: "Завершён",
};

class ApiError extends Error {
  status: number;

  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function api<T>(url: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  if (init.body && !headers.has("Content-Type")) headers.set("Content-Type", "application/json");
  const response = await fetch(url, { ...init, headers, credentials: "include" });
  if (!response.ok) {
    let message = `HTTP ${response.status}`;
    try {
      const payload = await response.json() as { detail?: string };
      if (payload.detail) message = payload.detail;
    } catch {
      // The status text is enough when the response has no JSON body.
    }
    throw new ApiError(response.status, message);
  }
  if (response.status === 204) return undefined as T;
  const type = response.headers.get("content-type") ?? "";
  return (type.includes("application/json") ? response.json() : response.text()) as Promise<T>;
}

function useResource<T>(url: string | null, refreshKey = 0) {
  const [data, setData] = useState<T | null>(null);
  const [loading, setLoading] = useState(Boolean(url));
  const [error, setError] = useState("");

  useEffect(() => {
    if (!url) {
      setData(null);
      setLoading(false);
      setError("");
      return;
    }
    const controller = new AbortController();
    setLoading(true);
    setError("");
    api<T>(url, { signal: controller.signal })
      .then(setData)
      .catch((reason: unknown) => {
        if (reason instanceof DOMException && reason.name === "AbortError") return;
        setError(reason instanceof Error ? reason.message : "Unknown error");
      })
      .finally(() => setLoading(false));
    return () => controller.abort();
  }, [refreshKey, url]);

  return { data, loading, error };
}

function formText(form: FormData, key: string): string {
  const value = form.get(key);
  return typeof value === "string" ? value : "";
}

function formatDate(value: string | null): string {
  if (!value) return "Не назначен";
  return new Date(value).toLocaleString("ru-RU", {
    day: "2-digit",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function toLocalInput(value: string | null): string {
  const date = value ? new Date(value) : new Date(Date.now() + 60 * 60 * 1000);
  const local = new Date(date.getTime() - date.getTimezoneOffset() * 60_000);
  return local.toISOString().slice(0, 16);
}

function teamLabel(name: string | null | undefined, tag: string | null | undefined, id: string | null): string {
  if (name) return tag ? `${name} [${tag}]` : name;
  return id ? `${id.slice(0, 8)}…` : "TBD";
}

function Empty({ title, text }: { title: string; text: string }) {
  return <div className="empty"><span>🕊️</span><h3>{title}</h3><p>{text}</p></div>;
}

function StatusChip({ value, kind = "neutral" }: { value: string; kind?: string }) {
  return <span className={`status-chip ${kind}`}>{value.replaceAll("_", " ")}</span>;
}

function MatchCard({ match, onOpen }: { match: Match; onOpen?: () => void }) {
  const attention = match.attention ?? match.status;
  return (
    <button className={`operation-card attention-${attention}`} onClick={onOpen} type="button">
      <div className="operation-head">
        <span>Матч #{match.number} · {stageNames[match.bracket_stage] ?? match.bracket_stage}</span>
        <StatusChip value={match.series_format.toUpperCase()} kind="series" />
      </div>
      <div className={`team-line ${match.winner_id === match.participant_a_id ? "winner" : ""}`}>
        <span>{teamLabel(match.participant_a_name, match.participant_a_tag, match.participant_a_id)}</span>
        <strong>{match.score_a ?? "—"}</strong>
      </div>
      <div className={`team-line ${match.winner_id === match.participant_b_id ? "winner" : ""}`}>
        <span>{teamLabel(match.participant_b_name, match.participant_b_tag, match.participant_b_id)}</span>
        <strong>{match.score_b ?? "—"}</strong>
      </div>
      <div className="operation-meta">
        <span>🗓️ {formatDate(match.scheduled_at)}</span>
        <b>{attentionLabels[attention] ?? attention}</b>
      </div>
    </button>
  );
}

function BracketBoard({ matches }: { matches: Match[] }) {
  const [zoom, setZoom] = useState(1);
  const groups = useMemo(() => {
    const result = new Map<string, Match[]>();
    for (const match of matches) {
      const key = `${match.bracket_stage}:${match.round_number}`;
      result.set(key, [...(result.get(key) ?? []), match]);
    }
    return [...result.entries()];
  }, [matches]);

  if (!matches.length) return <Empty title="Сетка ещё не создана" text="После генерации матчи появятся здесь." />;
  return (
    <section className="bracket-shell">
      <div className="bracket-tools">
        <span>🧩 {matches.length} матчей</span>
        <div>
          <button className="ghost" onClick={() => setZoom((value) => Math.max(.7, value - .1))} type="button">−</button>
          <b>{Math.round(zoom * 100)}%</b>
          <button className="ghost" onClick={() => setZoom((value) => Math.min(1.4, value + .1))} type="button">+</button>
        </div>
      </div>
      <div className="bracket-viewport">
        <div className="bracket-board" style={{ transform: `scale(${zoom})` }}>
          {groups.map(([key, roundMatches]) => {
            const [stage, round] = key.split(":");
            return (
              <section className="round-column" key={key}>
                <div className="round-title"><span>{stageNames[stage] ?? stage}</span><b>Раунд {round}</b></div>
                <div className="round-matches">
                  {roundMatches.map((match) => <MatchCard match={match} key={match.id} />)}
                </div>
              </section>
            );
          })}
        </div>
      </div>
    </section>
  );
}

function StandingsTable({ standings }: { standings: Standing[] }) {
  if (!standings.length) return <Empty title="Таблица пока пуста" text="Результаты Round Robin автоматически сформируют standings." />;
  return (
    <div className="table-wrap">
      <table>
        <thead><tr><th>#</th><th>Команда</th><th>И</th><th>В</th><th>Н</th><th>П</th><th>±</th><th>Очки</th></tr></thead>
        <tbody>{standings.map((row) => (
          <tr key={row.participant_id}>
            <td><b>{row.position}</b></td><td>{row.name}</td><td>{row.played}</td><td>{row.wins}</td>
            <td>{row.draws}</td><td>{row.losses}</td><td>{row.score_difference}</td><td><strong>{row.points}</strong></td>
          </tr>
        ))}</tbody>
      </table>
    </div>
  );
}

function PublicPage({ slug }: { slug: string }) {
  const { data, loading, error } = useResource<PublicTournament>(`/api/v1/public/tournaments/${slug}`);
  if (loading) return <div className="public-shell"><div className="skeleton large" /></div>;
  if (error || !data) return <div className="public-shell"><Empty title="Турнир не найден" text={error || "Проверьте публичную ссылку."} /></div>;
  return (
    <main className="public-shell">
      <a className="back" href="/">← Tournament Hub</a>
      <section className="hero-card">
        <div><p className="eyebrow">{data.game} · {data.format}</p><h1>{data.name}</h1><p>{data.description || "Описание турнира скоро появится."}</p></div>
        <div className="hero-stat"><span>Участники</span><strong>{data.registrations}</strong><b>{data.status}</b></div>
      </section>
      <section className="panel"><div className="panel-title"><h2>🏆 Турнирная сетка</h2><span>PUBLIC</span></div><BracketBoard matches={data.matches} /></section>
      <section className="panel"><div className="panel-title"><h2>📊 Таблица</h2><span>LIVE</span></div><StandingsTable standings={data.standings} /></section>
    </main>
  );
}

function MapPoolEditor({ tournament, entries, busy, runAction }: {
  tournament: Tournament;
  entries: MapPoolEntry[];
  busy: string;
  runAction: ActionRunner;
}) {
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const maps = formText(data, "maps").split(/\n|,/).map((item) => item.trim()).filter(Boolean);
    await runAction("map-pool", () => api(`/api/v1/tournaments/${tournament.id}/map-pool`, {
      method: "PUT",
      body: JSON.stringify({ default_series_format: formText(data, "series"), maps }),
    }));
  }

  return (
    <form className="editor-card" onSubmit={submit} key={`${tournament.id}:${entries.map((item) => item.map_name).join("|")}`}>
      <div><p className="eyebrow">TOURNAMENT RULES</p><h3>Map pool и формат серии</h3></div>
      <label>Формат по умолчанию
        <select name="series" defaultValue={tournament.default_series_format}>
          <option value="bo1">BO1</option><option value="bo3">BO3</option><option value="bo5">BO5</option>
        </select>
      </label>
      <label>Карты, по одной на строку
        <textarea name="maps" rows={8} defaultValue={entries.map((entry) => entry.map_name).join("\n")} placeholder="Mirage&#10;Inferno&#10;Nuke" />
      </label>
      <button disabled={busy === "map-pool"}>{busy === "map-pool" ? "Сохраняю…" : "Сохранить map pool"}</button>
      <small>После первого действия veto набор карт блокируется.</small>
    </form>
  );
}

function MatchDrawer({ match, mapPool, veto, maps, busy, runAction, onClose }: {
  match: Match;
  mapPool: MapPoolEntry[];
  veto: VetoAction[];
  maps: MatchMap[];
  busy: string;
  runAction: ActionRunner;
  onClose: () => void;
}) {
  const usedMaps = new Set(veto.map((item) => item.map_name.toLocaleLowerCase()));
  const remainingMaps = mapPool.filter((item) => !usedMaps.has(item.map_name.toLocaleLowerCase()));
  const terminal = ["completed", "technical_win", "cancelled"].includes(match.status);
  const participantOptions = [
    { id: match.participant_a_id, label: teamLabel(match.participant_a_name, match.participant_a_tag, match.participant_a_id) },
    { id: match.participant_b_id, label: teamLabel(match.participant_b_name, match.participant_b_tag, match.participant_b_id) },
  ].filter((item): item is { id: string; label: string } => Boolean(item.id));

  async function schedule(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    await runAction(`schedule:${match.id}`, () => api(`/api/v1/matches/${match.id}/schedule`, {
      method: "PUT",
      body: JSON.stringify({
        scheduled_at: new Date(formText(data, "scheduled_at")).toISOString(),
        series_format: formText(data, "series_format"),
        check_in_window_minutes: Number(formText(data, "window")),
        check_in_grace_minutes: Number(formText(data, "grace")),
      }),
    }));
  }

  async function submitVeto(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    await runAction(`veto:${match.id}`, () => api(`/api/v1/matches/${match.id}/veto`, {
      method: "POST",
      body: JSON.stringify({ team_id: formText(data, "team_id"), map_name: formText(data, "map_name") }),
    }));
  }

  async function mapResult(event: FormEvent<HTMLFormElement>, mapNumber: number) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    await runAction(`map:${match.id}:${mapNumber}`, () => api(`/api/v1/matches/${match.id}/maps/${mapNumber}/result`, {
      method: "POST",
      body: JSON.stringify({ score_a: Number(formText(data, "score_a")), score_b: Number(formText(data, "score_b")) }),
    }));
  }

  async function technicalResult(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    await runAction(`technical:${match.id}`, () => api(`/api/v1/matches/${match.id}/technical-result`, {
      method: "POST",
      body: JSON.stringify({
        winner_id: formText(data, "winner_id"),
        score_a: Number(formText(data, "score_a")),
        score_b: Number(formText(data, "score_b")),
        reason: formText(data, "reason"),
      }),
    }));
  }

  async function resolveReschedule(approve: boolean) {
    const request = match.pending_reschedule;
    if (!request) return;
    await runAction(`reschedule:${request.id}`, () => api(`/api/v1/reschedule-requests/${request.id}/resolve`, {
      method: "POST",
      body: JSON.stringify({ approve, resolution_note: approve ? "Одобрено в Organizer Console" : "Отклонено в Organizer Console" }),
    }));
  }

  return (
    <div className="drawer-backdrop" onMouseDown={onClose} role="presentation">
      <aside className="drawer" onMouseDown={(event) => event.stopPropagation()}>
        <div className="drawer-head">
          <div><p className="eyebrow">MATCH OPERATIONS</p><h2>Матч #{match.number}</h2></div>
          <button className="icon-button" onClick={onClose} type="button">×</button>
        </div>
        <div className="drawer-teams">
          <div><span>{teamLabel(match.participant_a_name, match.participant_a_tag, match.participant_a_id)}</span><strong>{match.score_a ?? 0}</strong><StatusChip value={match.participant_a_checked_in ? "checked in" : "not ready"} kind={match.participant_a_checked_in ? "good" : "warning"} /></div>
          <b>VS</b>
          <div><span>{teamLabel(match.participant_b_name, match.participant_b_tag, match.participant_b_id)}</span><strong>{match.score_b ?? 0}</strong><StatusChip value={match.participant_b_checked_in ? "checked in" : "not ready"} kind={match.participant_b_checked_in ? "good" : "warning"} /></div>
        </div>

        {match.pending_reschedule && (
          <section className="drawer-section alert-section">
            <div><h3>🔄 Запрос переноса</h3><p>{formatDate(match.pending_reschedule.proposed_at)} · {match.pending_reschedule.reason}</p></div>
            <div className="button-row"><button onClick={() => void resolveReschedule(true)} type="button">Одобрить</button><button className="danger" onClick={() => void resolveReschedule(false)} type="button">Отклонить</button></div>
          </section>
        )}

        <section className="drawer-section">
          <div className="section-title"><h3>🗓️ Расписание и check-in</h3><StatusChip value={match.status} /></div>
          <form className="form-grid" onSubmit={schedule} key={`${match.id}:${match.scheduled_at}:${match.series_format}`}>
            <label>Дата и время<input name="scheduled_at" type="datetime-local" defaultValue={toLocalInput(match.scheduled_at)} required /></label>
            <label>Серия<select name="series_format" defaultValue={match.series_format}><option value="bo1">BO1</option><option value="bo3">BO3</option><option value="bo5">BO5</option></select></label>
            <label>Окно check-in, мин<input name="window" type="number" min="5" max="180" defaultValue="30" /></label>
            <label>Grace period, мин<input name="grace" type="number" min="0" max="60" defaultValue="10" /></label>
            <button disabled={busy === `schedule:${match.id}`} className="span-two">Обновить расписание</button>
          </form>
          <div className="button-row">
            {participantOptions.map((team) => (
              <button className="ghost" key={team.id} onClick={() => void runAction(`checkin:${team.id}`, () => api(`/api/v1/matches/${match.id}/check-in`, { method: "POST", body: JSON.stringify({ team_id: team.id }) }))} type="button">
                Check-in {team.label}
              </button>
            ))}
          </div>
        </section>

        <section className="drawer-section">
          <div className="section-title"><h3>🗺️ Map veto</h3><span>{veto.length} действий</span></div>
          {veto.length ? <ol className="veto-list">{veto.map((item) => <li key={item.id}><b>{item.sequence}. {item.action}</b><span>{item.map_name}</span></li>)}</ol> : <p className="muted">Veto ещё не начат.</p>}
          {!terminal && remainingMaps.length > 0 && participantOptions.length === 2 && (
            <form className="inline-form" onSubmit={submitVeto}>
              <select name="team_id" defaultValue={participantOptions[0].id}>{participantOptions.map((team) => <option key={team.id} value={team.id}>{team.label}</option>)}</select>
              <select name="map_name" defaultValue={remainingMaps[0].map_name}>{remainingMaps.map((entry) => <option key={entry.id} value={entry.map_name}>{entry.map_name}</option>)}</select>
              <button disabled={busy === `veto:${match.id}`}>Следующее действие</button>
            </form>
          )}
        </section>

        <section className="drawer-section">
          <div className="section-title"><h3>🎯 Карты серии</h3><span>{maps.filter((item) => item.status === "completed").length}/{maps.length}</span></div>
          {maps.length ? <div className="map-results">{maps.map((item) => (
            <article key={item.id}>
              <div><b>#{item.map_number} {item.map_name}</b><StatusChip value={item.status} kind={item.status === "completed" ? "good" : "neutral"} /></div>
              {item.status === "completed" ? <strong>{item.score_a}:{item.score_b}</strong> : (
                <form onSubmit={(event) => void mapResult(event, item.map_number)}>
                  <input name="score_a" type="number" min="0" max="99" placeholder="A" required />
                  <span>:</span>
                  <input name="score_b" type="number" min="0" max="99" placeholder="B" required />
                  <button disabled={busy === `map:${match.id}:${item.map_number}`}>Записать</button>
                </form>
              )}
            </article>
          ))}</div> : <p className="muted">Карты появятся после pick/decider в veto.</p>}
        </section>

        {!terminal && participantOptions.length === 2 && (
          <section className="drawer-section danger-zone">
            <h3>⚠️ Технический результат</h3>
            <form className="form-grid" onSubmit={technicalResult}>
              <label>Победитель<select name="winner_id" defaultValue={participantOptions[0].id}>{participantOptions.map((team) => <option key={team.id} value={team.id}>{team.label}</option>)}</select></label>
              <label>Счёт A<input name="score_a" type="number" min="0" max="99" defaultValue="1" /></label>
              <label>Счёт B<input name="score_b" type="number" min="0" max="99" defaultValue="0" /></label>
              <label className="span-two">Причина<textarea name="reason" rows={3} minLength={5} placeholder="Неявка, нарушение регламента…" required /></label>
              <button className="danger span-two" disabled={busy === `technical:${match.id}`}>Зафиксировать технический исход</button>
            </form>
          </section>
        )}
      </aside>
    </div>
  );
}

function OrganizerConsole() {
  const [refreshKey, setRefreshKey] = useState(0);
  const [detailRefreshKey, setDetailRefreshKey] = useState(0);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [selectedMatchId, setSelectedMatchId] = useState<string | null>(null);
  const [view, setView] = useState<ViewName>("overview");
  const [busy, setBusy] = useState("");
  const [toast, setToast] = useState("");
  const { data: session, loading: sessionLoading } = useResource<Session>("/api/v1/auth/session", refreshKey);
  const { data: tournaments, loading: tournamentsLoading, error: tournamentsError } = useResource<Tournament[]>("/api/v1/tournaments", refreshKey);
  const operationsUrl = session && selectedId ? `/api/v1/tournaments/${selectedId}/operations` : null;
  const { data: operations, loading: operationsLoading, error: operationsError } = useResource<Operations>(operationsUrl, refreshKey);
  const { data: mapPool } = useResource<MapPoolEntry[]>(selectedId ? `/api/v1/tournaments/${selectedId}/map-pool` : null, refreshKey);
  const selectedMatch = operations?.matches.find((match) => match.id === selectedMatchId) ?? null;
  const { data: veto } = useResource<VetoAction[]>(selectedMatch ? `/api/v1/matches/${selectedMatch.id}/veto` : null, detailRefreshKey);
  const { data: maps } = useResource<MatchMap[]>(selectedMatch ? `/api/v1/matches/${selectedMatch.id}/maps` : null, detailRefreshKey);

  useEffect(() => {
    if (!selectedId && tournaments?.length) setSelectedId(tournaments[0].id);
  }, [selectedId, tournaments]);

  useEffect(() => setSelectedMatchId(null), [selectedId]);

  async function runAction(label: string, action: () => Promise<unknown>) {
    setBusy(label);
    setToast("");
    try {
      await action();
      setToast("Изменения сохранены");
      setRefreshKey((value) => value + 1);
      setDetailRefreshKey((value) => value + 1);
    } catch (reason) {
      setToast(reason instanceof Error ? reason.message : "Не удалось выполнить действие");
    } finally {
      setBusy("");
    }
  }

  async function logout() {
    await runAction("logout", () => api("/api/v1/auth/logout", { method: "POST" }));
  }

  const attentionMatches = operations?.matches.filter((match) => ["dispute", "reschedule", "late_check_in", "unscheduled", "veto_pending"].includes(match.attention ?? "")) ?? [];
  const upcomingMatches = operations?.matches.filter((match) => match.scheduled_at && !["completed", "technical_win", "cancelled"].includes(match.status)).slice(0, 8) ?? [];
  const scheduleMatches = [...(operations?.matches ?? [])].sort((a, b) => {
    if (!a.scheduled_at) return 1;
    if (!b.scheduled_at) return -1;
    return new Date(a.scheduled_at).getTime() - new Date(b.scheduled_at).getTime();
  });

  return (
    <main className="app-shell">
      <aside className="sidebar">
        <div className="brand"><span>🏆</span><div>Tournament Hub<small>v0.6 Organizer Console</small></div></div>
        <nav>
          <button className={view === "overview" ? "active" : ""} onClick={() => setView("overview")} type="button">⚡ Обзор</button>
          <button className={view === "matches" ? "active" : ""} onClick={() => setView("matches")} type="button">🎮 Матчи</button>
          <button className={view === "schedule" ? "active" : ""} onClick={() => setView("schedule")} type="button">🗓️ Расписание</button>
          <button className={view === "maps" ? "active" : ""} onClick={() => setView("maps")} type="button">🗺️ Map pool</button>
        </nav>
        <div className="sidebar-foot"><span>REST · WebSocket · Discord</span><a href="/api/docs">API Docs ↗</a></div>
      </aside>
      <section className="content">
        <header className="topbar">
          <div><p className="eyebrow">LIVE OPERATIONS</p><h1>Организаторская панель</h1></div>
          <div className="header-actions">
            {session ? <div className="profile-pill"><span>{session.user.display_name}</span><b>{session.user.role}</b></div> : null}
            {session ? <button className="ghost" onClick={() => void logout()} disabled={busy === "logout"}>Выйти</button> : <a className="discord-login" href={`/api/v1/auth/discord/login?redirect_uri=${encodeURIComponent(window.location.origin)}`}>Войти через Discord</a>}
          </div>
        </header>

        <section className="control-bar">
          <label>Турнир
            <select value={selectedId ?? ""} onChange={(event) => setSelectedId(event.target.value || null)} disabled={!tournaments?.length}>
              {(tournaments ?? []).map((item) => <option key={item.id} value={item.id}>{item.name} · {item.game}</option>)}
            </select>
          </label>
          {operations && <div className="control-meta"><StatusChip value={operations.tournament.status} kind="good" /><span>{operations.tournament.format.replaceAll("_", " ")}</span><span>{operations.tournament.default_series_format.toUpperCase()}</span><a href={`/api/v1/tournaments/${operations.tournament.id}/calendar.ics`}>Скачать .ics</a><a href={`/tournaments/${operations.tournament.slug}`}>Public ↗</a></div>}
        </section>

        {(sessionLoading || tournamentsLoading || operationsLoading) && <div className="skeleton" />}
        {tournamentsError && <Empty title="API недоступен" text={tournamentsError} />}
        {!sessionLoading && !session && (
          <section className="auth-gate"><span>🔐</span><div><h2>Нужен вход организатора</h2><p>Discord OAuth2 откроет расписание, veto, check-in и результаты. Публичные страницы турниров остаются доступны без входа.</p></div><a className="discord-login" href={`/api/v1/auth/discord/login?redirect_uri=${encodeURIComponent(window.location.origin)}`}>Продолжить через Discord</a></section>
        )}
        {session && operationsError && <Empty title="Нет доступа к operations" text={operationsError} />}

        {operations && (
          <>
            <section className="summary-grid">
              <article><span>Всего матчей</span><strong>{operations.summary.total_matches}</strong><small>{operations.summary.completed_matches} завершено</small></article>
              <article className={operations.summary.needs_attention ? "hot" : ""}><span>Требуют внимания</span><strong>{operations.summary.needs_attention}</strong><small>расписание · veto · check-in</small></article>
              <article><span>Назначены</span><strong>{operations.summary.scheduled_matches}</strong><small>{operations.summary.unscheduled_matches} без времени</small></article>
              <article><span>Готовы к старту</span><strong>{operations.summary.ready_matches}</strong><small>{operations.summary.pending_reschedules} переносов</small></article>
            </section>

            {view === "overview" && (
              <div className="dashboard-grid">
                <section className="panel attention-panel">
                  <div className="panel-title"><div><p className="eyebrow">ACTION QUEUE</p><h2>Что требует решения</h2></div><span>{attentionMatches.length}</span></div>
                  {attentionMatches.length ? <div className="operation-list">{attentionMatches.slice(0, 10).map((match) => <MatchCard match={match} key={match.id} onOpen={() => setSelectedMatchId(match.id)} />)}</div> : <Empty title="Очередь пуста" text="Все активные матчи настроены и идут по плану." />}
                </section>
                <section className="panel timeline-panel">
                  <div className="panel-title"><div><p className="eyebrow">NEXT UP</p><h2>Ближайшие матчи</h2></div><a href={`/api/v1/tournaments/${operations.tournament.id}/calendar.ics`}>.ics</a></div>
                  {upcomingMatches.length ? <div className="timeline">{upcomingMatches.map((match) => <button key={match.id} onClick={() => setSelectedMatchId(match.id)} type="button"><time>{formatDate(match.scheduled_at)}</time><div><b>Матч #{match.number}</b><span>{teamLabel(match.participant_a_name, match.participant_a_tag, match.participant_a_id)} vs {teamLabel(match.participant_b_name, match.participant_b_tag, match.participant_b_id)}</span></div><StatusChip value={match.series_format.toUpperCase()} kind="series" /></button>)}</div> : <Empty title="Расписание пусто" text="Назначьте время в карточке матча." />}
                </section>
              </div>
            )}

            {view === "matches" && (
              <section className="panel">
                <div className="panel-title"><div><p className="eyebrow">MATCH CENTER</p><h2>Все матчи турнира</h2></div><span>{operations.matches.length}</span></div>
                <div className="operations-grid">{operations.matches.map((match) => <MatchCard match={match} key={match.id} onOpen={() => setSelectedMatchId(match.id)} />)}</div>
              </section>
            )}

            {view === "schedule" && (
              <section className="panel">
                <div className="panel-title"><div><p className="eyebrow">CALENDAR</p><h2>Расписание</h2></div><a href={`/api/v1/tournaments/${operations.tournament.id}/calendar.ics`}>Экспорт .ics</a></div>
                <div className="schedule-board">{scheduleMatches.map((match) => <button key={match.id} onClick={() => setSelectedMatchId(match.id)} type="button"><time>{formatDate(match.scheduled_at)}</time><div><b>Матч #{match.number} · {match.series_format.toUpperCase()}</b><span>{teamLabel(match.participant_a_name, match.participant_a_tag, match.participant_a_id)} — {teamLabel(match.participant_b_name, match.participant_b_tag, match.participant_b_id)}</span></div><StatusChip value={attentionLabels[match.attention ?? ""] ?? match.status} kind={match.attention === "ready" ? "good" : "neutral"} /></button>)}</div>
              </section>
            )}

            {view === "maps" && (
              <div className="maps-layout">
                <MapPoolEditor tournament={operations.tournament} entries={mapPool ?? []} busy={busy} runAction={runAction} />
                <section className="panel veto-queue">
                  <div className="panel-title"><div><p className="eyebrow">VETO QUEUE</p><h2>Серии и карты</h2></div><span>{operations.matches.filter((match) => match.series_format !== "bo1").length}</span></div>
                  <div className="operation-list">{operations.matches.filter((match) => match.series_format !== "bo1" && !["completed", "technical_win", "cancelled"].includes(match.status)).map((match) => <MatchCard match={match} key={match.id} onOpen={() => setSelectedMatchId(match.id)} />)}</div>
                </section>
              </div>
            )}
          </>
        )}
      </section>
      {toast && <button className="toast" onClick={() => setToast("")} type="button">{toast}</button>}
      {selectedMatch && <MatchDrawer match={selectedMatch} mapPool={mapPool ?? []} veto={veto ?? []} maps={maps ?? []} busy={busy} runAction={runAction} onClose={() => setSelectedMatchId(null)} />}
    </main>
  );
}

const publicSlug = window.location.pathname.match(/^\/tournaments\/([^/]+)\/?$/)?.[1];
createRoot(document.getElementById("root")!).render(publicSlug ? <PublicPage slug={publicSlug} /> : <OrganizerConsole />);
