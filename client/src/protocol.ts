// Contrato con el servidor. Debe coincidir con server/app/game/room.py y server/app/sockets.py.

export const MIN_PLAYERS = 3;
export const MAX_PLAYERS = 12;
export const MAX_NAME_LENGTH = 16;
export const CODE_LENGTH = 4;

export type Phase = 'lobby' | 'voting' | 'results' | 'finished';

export interface PublicPlayer {
  id: string;
  name: string;
  connected: boolean;
  hasVoted: boolean;
}

export interface VoteResult {
  playerId: string;
  votes: number;
}

/** Estado de la sala que ven todos los clientes. Nunca incluye secretos (hostKey, votos individuales). */
export interface RoomState {
  code: string;
  phase: Phase;
  players: PublicPlayer[];
  /** Ronda actual empezando en 1. 0 en el lobby. */
  round: number;
  totalRounds: number;
  question: string | null;
  results: VoteResult[] | null;
  /** IDs de los jugadores más votados: les toca tomar. */
  losers: string[];
}

export type AckResponse<T extends object = object> = ({ ok: true } & T) | { ok: false; error: string };
export type Ack<T extends object = object> = (res: AckResponse<T>) => void;

export interface ClientToServerEvents {
  'host:create': (ack: Ack<{ code: string; hostKey: string }>) => void;
  'host:resume': (data: { code: string; hostKey: string }, ack: Ack) => void;
  'host:start': (ack: Ack) => void;
  /** En votación: cierra la votación. En resultados: pasa a la siguiente ronda. */
  'host:next': (ack: Ack) => void;
  'player:join': (
    data: { code: string; name: string; playerId?: string },
    ack: Ack<{ playerId: string }>,
  ) => void;
  'player:vote': (data: { targetId: string }, ack: Ack) => void;
}

export interface ServerToClientEvents {
  'room:state': (state: RoomState) => void;
}
