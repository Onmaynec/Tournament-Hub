import React, { useEffect, useMemo, useState } from "react";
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
  season_id: string | null;
  max_participants: number;
};


type Team = {
  id: string;
  name: string;
  tag: string;
  captain_id: string;
  rating: number;
  max_members: number;
  max_substitutes: number;
  roster_locked_at: string | null;
};

type Match = {
  id: string;
  number: number;
  round_number: number;
  bracket_stage: string;
  participant_a_id: string | null;
  participant_b_id: string | null;
  winner_id: string | null;
  score_a: number | null;
  score_b: number | null;
  status: string;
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

const stageNames: Record<string, string> = {
  winners: "Верхняя сетка",
  losers: "Нижняя сетка",
  grand_final: "Гранд-финал",
  reset_final: "Reset-финал",
  round_robin: "Круговой этап",
};

function useJson<T>(url: string | null) {
  const [data, setData] = useState<T | null>(null);
  const [loading, setLoading] = useState(Boolean(url));
  const [error, setError] = useState("");

  useEffect(() => {
    if (!url) return;
    const controller = new AbortController();
    setLoading(true);
    setError("");
    fetch(url, { signal: controller.signal })
      .then((response) => {
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        return response.json() as Promise<T>;
      })
      .then(setData)
      .catch((reason: Error) => {
        if (reason.name !== "AbortError") setError(reason.message);
      })
      .finally(() => setLoading(false));
    return () => controller.abort();
  }, [url]);

  return { data, loading, error };
}

function MatchCard({ match }: { match: Match }) {
  const compact = (value: string | null) => (value ? `${value.slice(0, 8)}…` : "Ожидается");
  return (
    <article className={`match-card status-${match.status}`}>
      <div className="match-head">
        <span>Матч #{match.number}</span>
        <b>{match.status}</b>
      </div>
      <div className={match.winner_id === match.participant_a_id ? "winner" : ""}>
        <span>{compact(match.participant_a_id)}</span><strong>{match.score_a ?? "—"}</strong>
      </div>
      <div className={match.winner_id === match.participant_b_id ? "winner" : ""}>
        <span>{compact(match.participant_b_id)}</span><strong>{match.score_b ?? "—"}</strong>
      </div>
    </article>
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

  if (!matches.length) return <Empty title="Сетка ещё не создана" text="После генерации матчи появятся здесь в реальном времени." />;

  return (
    <section className="bracket-shell">
      <div className="bracket-tools">
        <span>🧩 {matches.length} матчей</span>
        <div>
          <button className="ghost" onClick={() => setZoom((value) => Math.max(.7, value - .1))}>−</button>
          <b>{Math.round(zoom * 100)}%</b>
          <button className="ghost" onClick={() => setZoom((value) => Math.min(1.4, value + .1))}>+</button>
        </div>
      </div>
      <div className="bracket-viewport">
        <div className="bracket-board" style={{ transform: `scale(${zoom})` }}>
          {groups.map(([key, roundMatches]) => {
            const [stage, round] = key.split(":");
            return (
              <section className="round-column" key={key}>
                <div className="round-title">
                  <span>{stageNames[stage] ?? stage}</span>
                  <b>Раунд {round}</b>
                </div>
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
        <tbody>
          {standings.map((row) => (
            <tr key={row.participant_id}>
              <td><b>{row.position}</b></td><td>{row.name}</td><td>{row.played}</td><td>{row.wins}</td>
              <td>{row.draws}</td><td>{row.losses}</td><td>{row.score_difference}</td><td><strong>{row.points}</strong></td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Empty({ title, text }: { title: string; text: string }) {
  return <div className="empty"><span>🕊️</span><h3>{title}</h3><p>{text}</p></div>;
}

function PublicPage({ slug }: { slug: string }) {
  const { data, loading, error } = useJson<PublicTournament>(`/api/v1/public/tournaments/${slug}`);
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

function Dashboard() {
  const { data: tournaments, loading, error } = useJson<Tournament[]>("/api/v1/tournaments");
  const { data: teams } = useJson<Team[]>("/api/v1/teams");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [tab, setTab] = useState<"bracket" | "standings">("bracket");
  const selected = tournaments?.find((item) => item.id === selectedId) ?? tournaments?.[0] ?? null;
  const { data: matches } = useJson<Match[]>(selected ? `/api/v1/tournaments/${selected.id}/bracket` : null);
  const { data: standings } = useJson<Standing[]>(selected ? `/api/v1/tournaments/${selected.id}/standings` : null);

  useEffect(() => {
    if (!selectedId && tournaments?.length) setSelectedId(tournaments[0].id);
  }, [selectedId, tournaments]);

  return (
    <main className="shell">
      <aside className="sidebar">
        <div className="brand"><span>🏆</span><div>Tournament Hub<small>v0.4 Discord Automation</small></div></div>
        <nav>
          <a className="active">⚡ Dashboard</a><a>🏟️ Турниры</a><a>🧩 Сетки</a>
          <a>📊 Таблицы</a><a>👥 Команды</a><a>🔗 Аккаунты</a><a>🔔 Уведомления</a><a>🎮 Discord Automation</a>
        </nav>
      </aside>
      <section className="content">
        <header><div><p className="eyebrow">ORGANIZER CONSOLE</p><h1>Центр соревнований</h1></div><div className="header-actions"><a className="discord-login" href={`/api/v1/auth/discord/login?redirect_uri=${encodeURIComponent(window.location.origin)}`}>Войти через Discord</a><button>+ Создать турнир</button></div></header>
        <div className="stats">
          <article><span>Всего турниров</span><strong>{tournaments?.length ?? 0}</strong><small>в общей базе</small></article>
          <article><span>Команды</span><strong>{teams?.length ?? 0}</strong><small>единый ростер</small></article>
          <article><span>Связанные платформы</span><strong>3</strong><small>Telegram · Discord · Email</small></article>
        </div>
        <section className="panel tournament-panel">
          <div className="panel-title"><h2>Последние турниры</h2><span>LIVE DATA</span></div>
          {loading ? <div className="skeleton" /> : error ? <Empty title="API недоступен" text={error} /> : tournaments?.length ? (
            <div className="cards">
              {tournaments.map((item) => (
                <button className={`card ${selected?.id === item.id ? "selected" : ""}`} key={item.id} onClick={() => setSelectedId(item.id)}>
                  <div className="game">{item.game}</div><h3>{item.name}</h3>
                  <div className="meta"><span>{item.format}</span><b>{item.status}</b></div>
                </button>
              ))}
            </div>
          ) : <Empty title="Турниров пока нет" text="Создайте первый турнир через API или бота." />}
        </section>
        <section className="panel">
          <div className="panel-title"><h2>👥 Команды и ростеры</h2><span>v0.4</span></div>
          {teams?.length ? (
            <div className="cards">
              {teams.slice(0, 8).map((team) => (
                <article className="card team-card" key={team.id}>
                  <div className="game">[{team.tag}]</div>
                  <h3>{team.name}</h3>
                  <div className="meta"><span>Рейтинг {team.rating}</span><b>{team.roster_locked_at ? "ROSTER LOCK" : "OPEN"}</b></div>
                  <small>Состав: {team.max_members} + {team.max_substitutes} запасных</small>
                </article>
              ))}
            </div>
          ) : <Empty title="Команд пока нет" text="Создайте команду через API и пригласите игроков одноразовой ссылкой." />}
        </section>
        <section className="identity-grid">
          <article><span>🎮</span><h3>Match Rooms</h3><p>Приватные Discord-каналы создаются для активных матчей и архивируются после результата.</p></article>
          <article><span>🎖️</span><h3>Role Sync</h3><p>Роли участника, судьи, финалиста и чемпиона синхронизируются идемпотентно.</p></article>
          <article><span>📨</span><h3>Delivery Worker</h3><p>Redis-очередь, exponential backoff, защита от дублей и dead-letter статус.</p></article>
        </section>
        <section className="panel automation-panel">
          <div className="panel-title"><h2>🎮 Discord Automation</h2><span>v0.4</span></div>
          <div className="automation-grid">
            <article><b>OAuth2</b><span>HttpOnly cookies · CSRF state · refresh rotation</span></article>
            <article><b>Match-room lifecycle</b><span>create · reuse · archive/delete · audit</span></article>
            <article><b>Bot wizards</b><span>Telegram FSM · Discord Modal/Select</span></article>
            <article><b>Notification outbox</b><span>Telegram · Discord · Email · retry</span></article>
          </div>
        </section>
        {selected && (
          <section className="panel">
            <div className="workspace-head">
              <div><p className="eyebrow">{selected.game}</p><h2>{selected.name}</h2></div>
              <div className="tabs"><button className={tab === "bracket" ? "active" : "ghost"} onClick={() => setTab("bracket")}>🧩 Сетка</button><button className={tab === "standings" ? "active" : "ghost"} onClick={() => setTab("standings")}>📊 Таблица</button><a className="export" href={`/api/v1/tournaments/${selected.id}/export?format=csv`}>CSV</a><a className="public-link" href={`/tournaments/${selected.slug}`}>Публичная страница ↗</a></div>
            </div>
            {tab === "bracket" ? <BracketBoard matches={matches ?? []} /> : <StandingsTable standings={standings ?? []} />}
          </section>
        )}
      </section>
    </main>
  );
}

const publicSlug = window.location.pathname.match(/^\/tournaments\/([^/]+)\/?$/)?.[1];
createRoot(document.getElementById("root")!).render(publicSlug ? <PublicPage slug={publicSlug} /> : <Dashboard />);
