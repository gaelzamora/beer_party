import { useState, type FormEvent } from 'react';
import { CODE_LENGTH, MAX_NAME_LENGTH, type RoomState } from '../protocol';
import { BastaBoard } from '../components/BastaBoard';
import { Drinkers, KissDare, PickPartner, TwistBanner } from '../components/Twist';
import { Countdown } from '../components/Countdown';
import { GAME_LABELS, LEVEL_LABELS } from '../components/ModePicker';
import { GameSummary } from '../components/GameSummary';
import { QuestionForm } from '../components/QuestionForm';
import { ResultsChart } from '../components/ResultsChart';
import { VoteButtons } from '../components/VoteButtons';
import { socket, useOnConnect, useRoomState } from '../socket';

const STORAGE_KEY = 'party:player';

interface Session {
  code: string;
  name: string;
  playerId: string;
}

function loadSession(): Session | null {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    return raw ? (JSON.parse(raw) as Session) : null;
  } catch {
    return null;
  }
}

export function PlayerScreen() {
  const state = useRoomState();
  const [session, setSession] = useState<Session | null>(() => {
    const saved = loadSession();
    const urlCode = new URLSearchParams(window.location.search).get('code')?.toUpperCase();
    // Si el link es de otra sala, ignoramos la sesión guardada.
    return saved && (!urlCode || urlCode === saved.code) ? saved : null;
  });
  const [error, setError] = useState<string | null>(null);

  // Al reconectar (celular bloqueado, wifi que se cae) volvemos a entrar con el mismo playerId.
  const connected = useOnConnect(() => {
    if (!session) return;
    void socket.emitWithAck('player:join', session).then((res) => {
      if (res.ok) {
        // En el lobby el servidor borra al desconectado, así que puede darnos un id nuevo.
        if (res.playerId !== session.playerId) {
          const next = { ...session, playerId: res.playerId };
          localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
          setSession(next);
        }
        return;
      }
      localStorage.removeItem(STORAGE_KEY);
      setSession(null);
      setError(res.error);
    });
  });

  const join = async (code: string, name: string) => {
    setError(null);
    const res = await socket.emitWithAck('player:join', { code, name });
    if (!res.ok) return setError(res.error);
    const next = { code: code.toUpperCase(), name, playerId: res.playerId };
    localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
    setSession(next);
  };

  const leave = () => {
    localStorage.removeItem(STORAGE_KEY);
    window.location.href = '/play';
  };

  if (!session) return <JoinForm onJoin={join} error={error} />;

  return (
    <main className="player">
      {!connected && <div className="banner">Reconectando…</div>}
      {error && <div className="banner error">{error}</div>}
      <header className="player-header">
        <span>{session.name}</span>
        <button className="link" onClick={leave}>
          Salir
        </button>
      </header>
      {state ? (
        <PlayerView state={state} me={session.playerId} onError={setError} />
      ) : (
        <p className="center muted">Conectando…</p>
      )}
    </main>
  );
}

function JoinForm({ onJoin, error }: { onJoin: (code: string, name: string) => void; error: string | null }) {
  const [code, setCode] = useState(
    () => new URLSearchParams(window.location.search).get('code')?.toUpperCase() ?? '',
  );
  const [name, setName] = useState('');

  const submit = (e: FormEvent) => {
    e.preventDefault();
    onJoin(code, name);
  };

  return (
    <main className="center">
      <h1 className="logo">Party Room 🍻</h1>
      <form className="stack" onSubmit={submit}>
        <input
          placeholder="CÓDIGO"
          value={code}
          maxLength={CODE_LENGTH}
          autoCapitalize="characters"
          autoComplete="off"
          className="code-input"
          onChange={(e) => setCode(e.target.value.toUpperCase())}
        />
        <input
          placeholder="Tu nombre"
          value={name}
          maxLength={MAX_NAME_LENGTH}
          onChange={(e) => setName(e.target.value)}
        />
        {error && <p className="error-text">{error}</p>}
        <button className="big" disabled={code.length !== CODE_LENGTH || !name.trim()}>
          Entrar
        </button>
      </form>
    </main>
  );
}

function PlayerView({ state, me, onError }: { state: RoomState; me: string; onError: (e: string | null) => void }) {
  const myself = state.players.find((p) => p.id === me);

  if (state.phase === 'lobby') {
    return (
      <section className="center">
        <h2>¡Ya estás dentro!</h2>
        <p className="muted">Esperando a que el host empiece… ({state.players.length} jugadores)</p>
        <p>
          {GAME_LABELS[state.game]}
          {state.game === 'likely' && ` · ${LEVEL_LABELS[state.level]}`}
          {state.game === 'likely' && state.kisses && ' · 🔥 Más picante'}
        </p>
        {state.game === 'likely' && state.allowCustom && myself && <QuestionForm sent={myself.questionsSent} />}
      </section>
    );
  }

  if (state.phase === 'voting') {
    if (myself?.hasVoted) {
      return (
        <section className="center">
          <h2>Voto enviado ✅</h2>
          <Countdown state={state} />
          <p className="muted">Esperando a los demás…</p>
        </section>
      );
    }
    return (
      <section className="center">
        <p className="muted">¿Quién es más probable que…</p>
        <h2>{state.question}?</h2>
        <TwistBanner state={state} />
        <Countdown state={state} />
        <VoteButtons state={state} me={me} onError={onError} />
      </section>
    );
  }

  if (state.phase === 'results') {
    return (
      <section className="center">
        {state.drinkers.includes(me) && <h1 className="drink">¡Te toca tomar! 🍺</h1>}
        <Drinkers state={state} />
        <PickPartner state={state} me={me} onError={onError} />
        <KissDare state={state} me={me} onError={onError} />
        <p className="muted">¿Quién es más probable que {state.question}?</p>
        <ResultsChart state={state} />
        <Countdown state={state} />
      </section>
    );
  }

  if (state.phase !== 'finished') return <BastaBoard state={state} me={me} onError={onError} />;

  return (
    <section className="center">
      <h2>¡Se acabó! 🎉</h2>
      <GameSummary state={state} />
      <p className="muted">El host puede empezar otra partida</p>
      {state.game === 'likely' && state.allowCustom && myself && <QuestionForm sent={myself.questionsSent} />}
    </section>
  );
}
