import { useState, type FormEvent } from 'react';
import { MAX_QUESTION_LENGTH, MAX_QUESTIONS_PER_PLAYER } from '../protocol';
import { socket } from '../socket';

export function QuestionForm({ sent }: { sent: number }) {
  const [text, setText] = useState('');
  const [error, setError] = useState<string | null>(null);
  const left = MAX_QUESTIONS_PER_PLAYER - sent;

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    const res = await socket.emitWithAck('player:question', { text });
    if (res.ok) setText('');
    else setError(res.error);
  };

  if (left <= 0) return <p className="muted">Tus preguntas ya están dentro 🤫</p>;

  return (
    <form className="stack" onSubmit={submit}>
      <p className="muted">¿Quién es más probable que…</p>
      <input
        placeholder="escribe tu pregunta"
        value={text}
        maxLength={MAX_QUESTION_LENGTH}
        onChange={(e) => setText(e.target.value)}
      />
      {error && <p className="error-text">{error}</p>}
      <button className="secondary" disabled={text.trim().length < 3}>
        Agregar pregunta (te quedan {left})
      </button>
    </form>
  );
}
