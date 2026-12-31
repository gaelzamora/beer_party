import type { RoomState } from '../protocol';
import { playerName } from '../socket';

export function ResultsChart({ state }: { state: RoomState }) {
  const results = state.results ?? [];
  const max = results[0]?.votes ?? 1;
  return (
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
  );
}
