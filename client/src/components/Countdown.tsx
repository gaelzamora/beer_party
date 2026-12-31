import { useEffect, useState } from 'react';
import type { RoomState } from '../protocol';

/** Cuenta regresiva local. Se resincroniza con cada estado que manda el servidor. */
export function Countdown({ state }: { state: RoomState }) {
  const [left, setLeft] = useState(state.secondsLeft ?? 0);

  useEffect(() => {
    const end = Date.now() + (state.secondsLeft ?? 0) * 1000;
    const update = () => setLeft(Math.max(0, (end - Date.now()) / 1000));
    update();
    const timer = setInterval(update, 200);
    return () => clearInterval(timer);
  }, [state]);

  return <p className="countdown">{Math.ceil(left)}</p>;
}
