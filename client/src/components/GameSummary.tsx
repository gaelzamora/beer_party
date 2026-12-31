import type { RoomState } from '../protocol';
import { playerName } from '../socket';

export function GameSummary({ state }: { state: RoomState }) {
  const { summary } = state;
  if (!summary) return null;
  return (
    <>
      <ul className="titles">
        {summary.titles.map((t) => (
          <li key={t.title}>
            <span className="muted">
              {t.emoji} {t.title}
            </span>
            <strong>{t.playerIds.map((id) => playerName(state, id)).join(' y ')}</strong>
            <span className="muted">{t.detail}</span>
          </li>
        ))}
      </ul>
      <table className="ranking">
        <thead>
          <tr>
            <th>Jugador</th>
            <th>Tomó 🍺</th>
            <th>{summary.column}</th>
          </tr>
        </thead>
        <tbody>
          {summary.ranking.map((r) => (
            <tr key={r.playerId}>
              <td>{playerName(state, r.playerId)}</td>
              <td>{r.drinks}</td>
              <td>{r.score}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}
