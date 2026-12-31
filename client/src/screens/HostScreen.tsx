import { useState, type FormEvent } from 'react';
import { MAX_NAME_LENGTH, MIN_PLAYERS, type RoomState } from '../protocol';
import { BastaBoard } from '../components/BastaBoard';
import { Drinkers, KissDare, PickPartner, TwistBanner } from '../components/Twist';
import { Countdown } from '../components/Countdown';
import { ModePicker } from '../components/ModePicker';
import { GameSummary } from '../components/GameSummary';
import { QuestionForm } from '../components/QuestionForm';
import { ResultsChart } from '../components/ResultsChart';
import { VoteButtons } from '../components/VoteButtons';
import { socket, useOnConnect, useRoomState } from '../socket';

const STORAGE_KEY = 'party:host';
/** Datos del host cuando además juega. */
const PLAYER_KEY = 'party:host-player';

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

/** Si el host estaba jugando en esta sala, vuelve a entrar. Devuelve su id de jugador. */
async function rejoin(): Promise<string | null> {
  const player = JSON.parse(sessionStorage.getItem(PLAYER_KEY) ?? 'null');
  const room = JSON.parse(sessionStorage.getItem(STORAGE_KEY) ?? 'null');
  if (!player || player.code !== room?.code) return null;
  const res = await socket.emitWithAck('player:join', player);
  if (!res.ok) return null;
  sessionStorage.setItem(PLAYER_KEY, JSON.stringify({ ...player, playerId: res.playerId }));
  return res.playerId;
}

// Igual que `creating`: evita dos reconexiones simultáneas.
let connecting: Promise<string | null> | null = null;

function connectHost(onError: (msg: string) => void) {
  connecting ??= createOrResume(onError)
    .then(rejoin)
    .finally(() => {
      connecting = null;
    });
  return connecting;
}

export function HostScreen() {
  const state = useRoomState();
  const [error, setError] = useState<string | null>(null);
  const [me, setMe] = useState<string | null>(null);
  const connected = useOnConnect(() => void connectHost(setError).then(setMe));

  const join = async (name: string) => {
    if (!state) return;
    setError(null);
    const res = await socket.emitWithAck('player:join', { code: state.code, name });
    if (!res.ok) return setError(res.error);
    sessionStorage.setItem(PLAYER_KEY, JSON.stringify({ code: state.code, name, playerId: res.playerId }));
    setMe(res.playerId);
  };

  const start = async () => {
    setError(null);
    const res = await socket.emitWithAck('host:start');
    if (!res.ok) setError(res.error);
  };

  if (!state) return <main className="center muted">Creando sala… (si el servidor estaba dormido, puede tardar un minuto)</main>;

  return (
    <main className="host">
      {!connected && <div className="banner">Reconectando…</div>}
      {error && <div className="banner error">{error}</div>}
      {state.phase === 'lobby' && <Lobby state={state} me={me} onJoin={join} onStart={start} onError={setError} />}
      {state.phase === 'voting' && <Voting state={state} me={me} onError={setError} />}
      {state.phase === 'results' && <Results state={state} me={me} onError={setError} />}
      <BastaBoard state={state} me={state.players.some((p) => p.id === me) ? me : null} onError={setError} />
      {state.phase === 'finished' && (
        <section className="center">
          <h1>¡Se acabó! 🎉</h1>
          <GameSummary state={state} />
          {state.players.map((p) => state.game === 'likely' && state.allowCustom && p.id === me && <QuestionForm key={p.id} sent={p.questionsSent} />)}
          <ModePicker state={state} onError={setError} />
          <button className="big" onClick={start}>
            Jugar otra vez
          </button>
        </section>
      )}
    </main>
  );
}

interface LobbyProps {
  state: RoomState;
  me: string | null;
  onJoin: (name: string) => void;
  onStart: () => void;
  onError: (error: string | null) => void;
}

function HostJoinForm({ onJoin }: { onJoin: (name: string) => void }) {
  const [name, setName] = useState('');
  const submit = (e: FormEvent) => {
    e.preventDefault();
    onJoin(name);
  };
  return (
    <form className="stack" onSubmit={submit}>
      <input
        placeholder="Tu nombre"
        value={name}
        maxLength={MAX_NAME_LENGTH}
        onChange={(e) => setName(e.target.value)}
      />
      <button className="secondary" disabled={!name.trim()}>
        Yo también juego
      </button>
    </form>
  );
}

function Lobby({ state, me, onJoin, onStart, onError }: LobbyProps) {
  const joinUrl = `${window.location.origin}/play?code=${state.code}`;
  const online = state.players.filter((p) => p.connected);
  return (
    <section className="center">
      <p className="muted">Entra desde tu celular a</p>
      <p className="url">{joinUrl.replace(/^https?:\/\//, '').replace(/\?.*$/, '')}</p>
      <p className="muted">con el código</p>
      <p className="code">{state.code}</p>
      <ModePicker state={state} onError={onError} />
      <ul className="chips">
        {online.map((p) => (
          <li key={p.id}>{p.name}</li>
        ))}
      </ul>
      {!state.players.some((p) => p.id === me) && <HostJoinForm onJoin={onJoin} />}
      {state.players.map((p) => state.game === 'likely' && state.allowCustom && p.id === me && <QuestionForm key={p.id} sent={p.questionsSent} />)}
      {state.game === 'likely' && state.allowCustom && state.customCount > 0 && <p className="muted">Preguntas del grupo listas: {state.customCount}</p>}
      <button className="big" disabled={online.length < MIN_PLAYERS} onClick={onStart}>
        {online.length < MIN_PLAYERS
          ? `Faltan ${MIN_PLAYERS - online.length} jugadores`
          : `Empezar con ${online.length} jugadores`}
      </button>
    </section>
  );
}

interface VotingProps {
  state: RoomState;
  me: string | null;
  onError: (error: string | null) => void;
}

function Voting({ state, me, onError }: VotingProps) {
  const myself = state.players.find((p) => p.id === me);
  const online = state.players.filter((p) => p.connected);
  const voted = online.filter((p) => p.hasVoted).length;
  return (
    <section className="center">
      <p className="muted">
        Ronda {state.round} de {state.totalRounds}
      </p>
      <h2 className="question-label">¿Quién es más probable que…</h2>
      <h1 className="question">{state.question}?</h1>
      <TwistBanner state={state} />
      <Countdown state={state} />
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
      {myself && !myself.hasVoted && <VoteButtons state={state} me={myself.id} onError={onError} />}
    </section>
  );
}

interface ResultsProps {
  state: RoomState;
  me: string | null;
  onError: (error: string | null) => void;
}

function Results({ state, me, onError }: ResultsProps) {
  const isLast = state.round >= state.totalRounds;
  return (
    <section className="center">
      <h2 className="question-label">¿Quién es más probable que {state.question}?</h2>
      <Drinkers state={state} />
      {me && state.drinkers.includes(me) && <h2 className="drink">¡Te toca tomar! 🍺</h2>}
      <PickPartner state={state} me={me} onError={onError} />
      <KissDare state={state} me={me} onError={onError} />
      <ResultsChart state={state} />
      <p className="muted">{isLast ? 'Termina en' : 'Siguiente pregunta en'}</p>
      <Countdown state={state} />
    </section>
  );
}
