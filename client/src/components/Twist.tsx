import type { RoomState, Twist } from '../protocol';
import { playerName, socket } from '../socket';

const TWISTS: Record<Twist, string> = {
  doble: '🍺🍺 Doble trago: el más votado toma dos',
  compartido: '🤝 Castigo compartido: el más votado elige quién toma con él',
  traicion: '🗡️ Traición: toman quienes voten por el más votado',
};

export function TwistBanner({ state }: { state: RoomState }) {
  return state.twist ? <p className="notice">{TWISTS[state.twist]}</p> : null;
}

/** Quién toma en esta ronda de "¿Quién es más probable?". */
export function Drinkers({ state }: { state: RoomState }) {
  const names = (ids: string[]) => ids.map((id) => playerName(state, id)).join(' y ');
  if (state.losers.length === 0) return <h1>Nadie votó 🤷</h1>;
  return (
    <>
      <TwistBanner state={state} />
      {state.twist === 'traicion' && <p>El más votado: {names(state.losers)} (se salva)</p>}
      <h1 className="loser">
        {names(state.drinkers)} {state.twist === 'doble' ? '¡dos tragos!' : '¡a tomar!'} 🍺
      </h1>
      {Object.entries(state.picks).map(([loser, target]) => (
        <h2 key={loser}>
          {names([loser])} arrastra a {names([target])} 🤝
        </h2>
      ))}
    </>
  );
}

export function PickPartner({ state, me, onError }: { state: RoomState; me: string | null; onError: (e: string | null) => void }) {
  if (state.twist !== 'compartido' || !me || !state.losers.includes(me) || state.picks[me]) return null;

  const pick = async (targetId: string) => {
    onError(null);
    const res = await socket.emitWithAck('player:pick', { targetId });
    if (!res.ok) onError(res.error);
  };

  return (
    <>
      <p>¿Quién toma contigo?</p>
      <div className="options">
        {state.players
          .filter((p) => p.id !== me)
          .map((p) => (
            <button key={p.id} onClick={() => pick(p.id)}>
              {p.name}
            </button>
          ))}
      </div>
    </>
  );
}
