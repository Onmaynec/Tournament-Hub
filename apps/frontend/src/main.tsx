import React, { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import "./styles.css";

type Tournament = {
  id: string;
  name: string;
  game: string;
  status: string;
  format: string;
};

function App() {
  const [tournaments, setTournaments] = useState<Tournament[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    fetch("/api/v1/tournaments")
      .then((response) => response.json())
      .then(setTournaments)
      .finally(() => setLoading(false));
  }, []);

  return (
    <main className="shell">
      <aside className="sidebar">
        <div className="brand"><span>🏆</span> Tournament Hub</div>
        <nav>
          <a className="active">⚡ Dashboard</a>
          <a>🏟️ Турниры</a>
          <a>👥 Команды</a>
          <a>⚔️ Матчи</a>
          <a>⚖️ Споры</a>
          <a>📈 Рейтинг</a>
        </nav>
      </aside>
      <section className="content">
        <header>
          <div>
            <p className="eyebrow">ORGANIZER CONSOLE</p>
            <h1>Панель турниров</h1>
          </div>
          <button>+ Создать турнир</button>
        </header>
        <div className="stats">
          <article><span>Активные турниры</span><strong>{tournaments.length}</strong></article>
          <article><span>Матчи сегодня</span><strong>0</strong></article>
          <article><span>Открытые споры</span><strong>0</strong></article>
        </div>
        <section className="panel">
          <div className="panel-title"><h2>Последние турниры</h2><span>LIVE DATA</span></div>
          {loading ? (
            <div className="skeleton" />
          ) : tournaments.length ? (
            <div className="cards">
              {tournaments.map((item) => (
                <article className="card" key={item.id}>
                  <div className="game">{item.game}</div>
                  <h3>{item.name}</h3>
                  <div className="meta"><span>{item.format}</span><b>{item.status}</b></div>
                </article>
              ))}
            </div>
          ) : (
            <div className="empty"><span>🕊️</span><h3>Турниров пока нет</h3><p>Создайте первый турнир через API или бота.</p></div>
          )}
        </section>
      </section>
    </main>
  );
}

createRoot(document.getElementById("root")!).render(<App />);
