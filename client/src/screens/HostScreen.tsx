import { useState } from 'react';
import { MIN_PLAYERS, type RoomState } from '../protocol';
import { playerName, socket, useOnConnect, useRoomState } from '../socket';

const STORAGE_KEY = 'party:host';

// Evita crear dos salas si el efecto corre dos veces (React StrictMode en desarrollo).
let creating: Promise<void> | null = null;

async function createOrResume(onError: (msg: string) => void) {
  const saved = sessionStorage.getItem(STORAGE_KEY);
  if (saved) {
    const res = await socket.emitWithAck('host:resume', JSON.parse(saved));
    if (res.ok) return;
    sessionStorage.removeItem(STORAGE_KEY); // La sala expiró: creamos otra.
  }
  creating ??= socket.emitWithAck('host:create').then((res) => {
    creating = null;
    if (!res.ok) return onError(res.error);
    sessionStorage.setItem(STORAGE_KEY, JSON.stringify({ code: res.code, hostKey: res.hostKey }));
  });
  await creating;
}

export function HostScreen() {
  const state = useRoomState();
  const [error, setError] = useState<string | null>(null);
  const connected = useOnConnect(() => void createOrResume(setError));

  const send = async (event: 'host:start' | 'host:next') => {
    setError(null);
    const res = await socket.emitWithAck(event);
    if (!res.ok) setError(res.error);
  };

  if (!state) return <main className="center muted">Creando sala… (si el servidor estaba dormido, puede tardar un minuto)</main>;

  return (
    <main className="host">
      {!connected && <div className="banner">Reconectando…</div>}
      {error && <div className="banner error">{error}</div>}
      {state.phase === 'lobby' && <Lobby state={state} onStart={() => send('host:start')} />}
      {state.phase === 'voting' && <Voting state={state} onClose={() => send('host:next')} />}
      {state.phase === 'results' && <Results state={state} onNext={() => send('host:next')} />}
      {state.phase === 'finished' && (
        <section className="center">
          <h1>¡Se acabó! 🎉</h1>
          <button className="big" onClick={() => send('host:start')}>
            Jugar otra vez
          </button>
        </section>
      )}
    </main>
  );
}

function Lobby({ state, onStart }: { state: RoomState; onStart: () => void }) {
  const joinUrl = `${window.location.origin}/play?code=${state.code}`;
  const online = state.players.filter((p) => p.connected);
  return (
    <section className="center">
      <p className="muted">Entra desde tu celular a</p>
      <p className="url">{joinUrl.replace(/^https?:\/\//, '').replace(/\?.*$/, '')}</p>
      <p className="muted">con el código</p>
      <p className="code">{state.code}</p>
      <ul className="chips">
        {online.map((p) => (
          <li key={p.id}>{p.name}</li>
        ))}
      </ul>
      <button className="big" disabled={online.length < MIN_PLAYERS} onClick={onStart}>
        {online.length < MIN_PLAYERS
          ? `Faltan ${MIN_PLAYERS - online.length} jugadores`
          : `Empezar con ${online.length} jugadores`}
      </button>
    </section>
  );
}

function Voting({ state, onClose }: { state: RoomState; onClose: () => void }) {
  const online = state.players.filter((p) => p.connected);
  const voted = online.filter((p) => p.hasVoted).length;
  return (
    <section className="center">
      <p className="muted">
        Ronda {state.round} de {state.totalRounds}
      </p>
      <h2 className="question-label">¿Quién es más probable que…</h2>
      <h1 className="question">{state.question}?</h1>
      <p className="muted">
        {voted} de {online.length} ya votaron
      </p>
      <ul className="chips">
        {state.players.map((p) => (
          <li key={p.id} className={p.hasVoted ? 'done' : p.connected ? '' : 'offline'}>
            {p.name}
          </li>
        ))}
      </ul>
      <button className="secondary" onClick={onClose}>
        Cerrar votación
      </button>
    </section>
  );
}

function Results({ state, onNext }: { state: RoomState; onNext: () => void }) {
  const results = state.results ?? [];
  const max = results[0]?.votes ?? 1;
  const isLast = state.round >= state.totalRounds;
  return (
    <section className="center">
      <h2 className="question-label">¿Quién es más probable que {state.question}?</h2>
      {state.losers.length > 0 ? (
        <h1 className="loser">
          {state.losers.map((id) => playerName(state, id)).join(' y ')} ¡a tomar! 🍺
        </h1>
      ) : (
        <h1>Nadie votó 🤷</h1>
      )}
      <ul className="bars">
        {results.map((r) => (
          <li key={r.playerId}>
            <span>{playerName(state, r.playerId)}</span>
            <div className="bar" style={{ width: `${(r.votes / max) * 100}%` }}>
              {r.votes}
            </div>
          </li>
        ))}
      </ul>
      <button className="big" onClick={onNext}>
        {isLast ? 'Terminar' : 'Siguiente ronda'}
      </button>
    </section>
  );
}
