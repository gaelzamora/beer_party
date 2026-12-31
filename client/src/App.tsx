import { useState } from 'react';
import { HostScreen } from './screens/HostScreen';
import { PlayerScreen } from './screens/PlayerScreen';

type Mode = 'home' | 'host' | 'play';

function initialMode(): Mode {
  const path = window.location.pathname;
  if (path.startsWith('/host')) return 'host';
  if (path.startsWith('/play')) return 'play';
  return 'home';
}

export function App() {
  const [mode, setMode] = useState<Mode>(initialMode);

  const go = (next: Mode, url: string) => {
    window.history.pushState(null, '', url);
    setMode(next);
  };

  if (mode === 'host') return <HostScreen />;
  if (mode === 'play') return <PlayerScreen />;

  return (
    <main className="center">
      <h1 className="logo">Party Room 🍻</h1>
      <p className="muted">¿Quién es más probable que…?</p>
      <div className="stack">
        <button className="big" onClick={() => go('play', '/play')}>
          Unirme con código
        </button>
        <button className="big secondary" onClick={() => go('host', '/host')}>
          Crear sala (pantalla principal)
        </button>
      </div>
    </main>
  );
}
