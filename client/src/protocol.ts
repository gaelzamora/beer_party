// Contrato con el servidor. Debe coincidir con server/app/game/ y server/app/sockets.py.

export const MIN_PLAYERS = 3;
export const MAX_PLAYERS = 12;
export const MAX_NAME_LENGTH = 16;
export const CODE_LENGTH = 4;
export const MAX_QUESTIONS_PER_PLAYER = 3;
export const MAX_QUESTION_LENGTH = 100;

export type Phase = 'lobby' | 'voting' | 'results' | 'turn' | 'challenge' | 'round_end' | 'finished';
export type Game = 'likely' | 'basta';
export type Twist = 'doble' | 'compartido' | 'traicion' | 'beso';

export interface BastaState {
  category: string;
  letters: string[];
  used: string[];
  turnId: string;
  lastPlay: { playerId: string; letter: string } | null;
  challenge: { challengerId: string; authorId: string; letter: string; voted: string[] } | null;
  verdict: { drinkerId: string; rejected: boolean; letter: string } | null;
  outcome: { drinkers: string[]; reason: 'timeout' | 'letters' } | null;
}

export interface PublicPlayer {
  id: string;
  name: string;
  connected: boolean;
  hasVoted: boolean;
  questionsSent: number;
}

export type Level = 'normal' | 'picante' | 'mezclado';

export interface Settings {
  level: Level;
  /** Si los jugadores pueden escribir preguntas. */
  allowCustom: boolean;
  game: Game;
  /** Si salen retos de beso en "¿Quién es más probable?". */
  kisses: boolean;
}

export interface Summary {
  /** Título de la columna `score`: votos o palabras, según el juego. */
  column: string;
  ranking: { playerId: string; drinks: number; score: number }[];
  titles: { emoji: string; title: string; detail: string; playerIds: string[] }[];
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
  game: Game;
  twist: Twist | null;
  drinkers: string[];
  /** Castigo compartido: perdedor -> compañero de trago. */
  picks: Record<string, string>;
  basta: BastaState | null;
  kisses: boolean;
  /** `passed` es null mientras los elegidos no han respondido. */
  kiss: { playerIds: string[]; answered: string[]; passed: string[] | null } | null;
  /** Preguntas de jugadores que todavía no salen. */
  customCount: number;
  level: Level;
  allowCustom: boolean;
  /** Solo viene cuando la partida terminó. */
  summary: Summary | null;
  /** Segundos que le quedan a la fase actual, o null si no hay cuenta regresiva. */
  secondsLeft: number | null;
}

export type AckResponse<T extends object = object> = ({ ok: true } & T) | { ok: false; error: string };
export type Ack<T extends object = object> = (res: AckResponse<T>) => void;

export interface ClientToServerEvents {
  'host:create': (ack: Ack<{ code: string; hostKey: string }>) => void;
  'host:resume': (data: { code: string; hostKey: string }, ack: Ack) => void;
  'host:start': (ack: Ack) => void;
  'player:join': (
    data: { code: string; name: string; playerId?: string },
    ack: Ack<{ playerId: string }>,
  ) => void;
  'host:settings': (data: Settings, ack: Ack) => void;
  'player:question': (data: { text: string }, ack: Ack) => void;
  'player:vote': (data: { targetId: string }, ack: Ack) => void;
  'player:letter': (data: { letter: string }, ack: Ack) => void;
  'player:challenge': (ack: Ack) => void;
  'player:judge': (data: { valid: boolean }, ack: Ack) => void;
  'player:kiss': (data: { accept: boolean }, ack: Ack) => void;
  'player:pick': (data: { targetId: string }, ack: Ack) => void;
}

export interface ServerToClientEvents {
  'room:state': (state: RoomState) => void;
}
