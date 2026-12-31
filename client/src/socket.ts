import { useEffect, useRef, useState } from 'react';
import { io, type Socket } from 'socket.io-client';
import type { ClientToServerEvents, RoomState, ServerToClientEvents } from './protocol';

export type GameSocket = Socket<ServerToClientEvents, ClientToServerEvents>;

const serverUrl: string | undefined = import.meta.env.VITE_SERVER_URL;
export const socket: GameSocket = serverUrl ? io(serverUrl) : io();

/** Último estado de sala recibido del servidor. */
export function useRoomState(): RoomState | null {
  const [state, setState] = useState<RoomState | null>(null);
  useEffect(() => {
    socket.on('room:state', setState);
    return () => {
      socket.off('room:state', setState);
    };
  }, []);
  return state;
}

export function useOnConnect(onConnect: () => void): boolean {
  const [connected, setConnected] = useState(socket.connected);
  const callback = useRef(onConnect);
  callback.current = onConnect;

  useEffect(() => {
    const handleConnect = () => {
      setConnected(true);
      callback.current();
    };
    const handleDisconnect = () => setConnected(false);
    socket.on('connect', handleConnect);
    socket.on('disconnect', handleDisconnect);
    if (socket.connected) handleConnect();
    return () => {
      socket.off('connect', handleConnect);
      socket.off('disconnect', handleDisconnect);
    };
  }, []);
  return connected;
}

export function playerName(state: RoomState, id: string): string {
  return state.players.find((p) => p.id === id)?.name ?? '???';
}
