import type { CSSProperties } from 'react';
import type { AckResponse, BastaState, RoomState } from '../protocol';
import { playerName, socket } from '../socket';
import { Countdown } from './Countdown';

interface Props {
  state: RoomState;
  /** Id de jugador, o null si esta pantalla solo muestra la partida. */
  me: string | null;
  onError: (error: string | null) => void;
}

/** La misma vista sirve para la pantalla principal y los celulares. */
export function BastaBoard({ state, me, onError }: Props) {
  const basta = state.basta;
  if (!basta) return null;

  const name = (id: string) => (id === me ? 'Tú' : playerName(state, id));
  const myTurn = state.phase === 'turn' && basta.turnId === me;

  const act = async (request: Promise<AckResponse>) => {
    onError(null);
    const res = await request;
    if (!res.ok) onError(res.error);
  };

  if (state.phase === 'round_end') return <RoundEnd state={state} basta={basta} me={me} />;

  const { challenge, lastPlay, verdict } = basta;

  return (
    <section className="center">
      <p className="muted">
        Basta · Ronda {state.round} de {state.totalRounds}
      </p>
      <h1 className="category">{basta.category}</h1>

      {state.phase === 'challenge' && challenge ? (
        <>
          <h2>
            {name(challenge.challengerId)} reclama la <span className="letter">{challenge.letter}</span> de{' '}
            {name(challenge.authorId)}
          </h2>
          <Countdown state={state} />
          {me && me !== challenge.authorId && !challenge.voted.includes(me) ? (
            <div className="options">
              <button className="big" onClick={() => act(socket.emitWithAck('player:judge', { valid: true }))}>
                ✅ Sí vale
              </button>
              <button className="big secondary" onClick={() => act(socket.emitWithAck('player:judge', { valid: false }))}>
                ❌ No vale
              </button>
            </div>
          ) : (
            <p className="muted">El grupo está votando…</p>
          )}
        </>
      ) : (
        <>
          {verdict && (
            <p className="notice">
              La {verdict.letter} {verdict.rejected ? 'no valió' : 'sí valió'}: toma {name(verdict.drinkerId)} 🍺
            </p>
          )}
          <h2 className={myTurn ? 'drink' : ''}>
            {myTurn ? '¡Tu turno! Dilo y toca la letra' : `Turno de ${name(basta.turnId)}`}
          </h2>
          <div className="wheel">
            {basta.letters.map((letter, i) => {
              const angle = (i / basta.letters.length) * 2 * Math.PI - Math.PI / 2;
              const style: CSSProperties = {
                left: `${50 + 43 * Math.cos(angle)}%`,
                top: `${50 + 43 * Math.sin(angle)}%`,
              };
              const used = basta.used.includes(letter);
              return (
                <button
                  key={letter}
                  style={style}
                  className={used ? 'key used' : 'key'}
                  disabled={used || !myTurn}
                  onClick={() => act(socket.emitWithAck('player:letter', { letter }))}
                >
                  {letter}
                </button>
              );
            })}
            <div className="wheel-center">
              <Countdown state={state} />
            </div>
          </div>
          {me && lastPlay && lastPlay.playerId !== me && (
            <button className="big secondary" onClick={() => act(socket.emitWithAck('player:challenge'))}>
              🚨 ¡No vale la {lastPlay.letter} de {name(lastPlay.playerId)}!
            </button>
          )}
        </>
      )}
    </section>
  );
}

function RoundEnd({ state, basta, me }: { state: RoomState; basta: BastaState; me: string | null }) {
  if (!basta.outcome) return null;
  const { drinkers, reason } = basta.outcome;
  const iDrink = me !== null && drinkers.includes(me);
  return (
    <section className="center">
      <h2>{reason === 'letters' ? '¡Se acabaron las letras! Brindis de todos' : '⏰ ¡Se acabó el tiempo!'}</h2>
      {reason === 'timeout' && (
        <h1 className="loser">{drinkers.map((id) => playerName(state, id)).join(' y ')} ¡a tomar! 🍺</h1>
      )}
      {iDrink && <h2 className="drink">¡Te toca tomar! 🍺</h2>}
      <p className="muted">{state.round >= state.totalRounds ? 'Termina en' : 'Siguiente categoría en'}</p>
      <Countdown state={state} />
    </section>
  );
}
