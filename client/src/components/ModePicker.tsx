import type { Level, RoomState, Settings } from '../protocol';
import { socket } from '../socket';

export const LEVEL_LABELS: Record<Level, string> = {
  normal: '🙂 Normal',
  picante: '🌶️ Picante',
  mezclado: '🔀 Mezclado',
};

export function ModePicker({ state, onError }: { state: RoomState; onError: (e: string | null) => void }) {
  const change = async (patch: Partial<Settings>) => {
    onError(null);
    const res = await socket.emitWithAck('host:settings', {
      level: state.level,
      allowCustom: state.allowCustom,
      ...patch,
    });
    if (!res.ok) onError(res.error);
  };

  const option = (label: string, active: boolean, patch: Partial<Settings>) => (
    <button key={label} className={active ? '' : 'secondary'} aria-pressed={active} onClick={() => change(patch)}>
      {label}
    </button>
  );

  return (
    <>
      <div className="options">
        {(Object.keys(LEVEL_LABELS) as Level[]).map((level) =>
          option(LEVEL_LABELS[level], state.level === level, { level }),
        )}
      </div>
      <div className="options">
        {option('🎲 Aleatorias', !state.allowCustom, { allowCustom: false })}
        {option('✍️ Del grupo', state.allowCustom, { allowCustom: true })}
      </div>
    </>
  );
}
