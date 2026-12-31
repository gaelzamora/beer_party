import type { RoomState } from '../protocol';
import { socket } from '../socket';

interface Props {
  state: RoomState;
  me: string;
  onError: (error: string | null) => void;
}

export function VoteButtons({ state, me, onError }: Props) {
  const vote = async (targetId: string) => {
    onError(null);
    const res = await socket.emitWithAck('player:vote', { targetId });
    if (!res.ok) onError(res.error);
  };

  return (
    <div className="stack">
      {state.players.map((p) => (
        <button key={p.id} className="vote" onClick={() => vote(p.id)}>
          {p.name}
          {p.id === me && ' (tú)'}
        </button>
      ))}
    </div>
  );
}
