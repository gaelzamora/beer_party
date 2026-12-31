# Party Room 🍻

Juego de fiesta multijugador: una pantalla principal crea la sala y los demás entran desde su celular con un código de 4 letras. Primer minijuego: **¿Quién es más probable que...?**

## Stack

- Backend: Python, FastAPI, python-socketio
- Frontend: React, TypeScript, Vite

## Cómo correrlo

Requiere Node 20+ y Python 3.11+.

```bash
npm run setup   # solo la primera vez
npm run dev
```

Abre la URL "Network" que muestra Vite (por ejemplo `http://192.168.x.x:5173`) y elige "Crear sala". Los celulares deben estar en el mismo wifi. Si abres `localhost`, la pantalla mostrará una dirección que los celulares no pueden usar.

## Pruebas

```bash
npm test
npm run typecheck
```

## Producción

```bash
npm run build
npm start       # FastAPI sirve el frontend en el puerto 3001 (o $PORT)
```

## Despliegue: Render (backend) + Vercel (frontend)

| Render (Web Service) | Valor |
|---|---|
| Root Directory | `server` |
| Build Command | `pip install -r requirements.txt` |
| Start Command | `uvicorn app.main:app --host 0.0.0.0 --port $PORT` |
| Health Check Path | `/health` |
| `ALLOWED_ORIGINS` | URL del frontend, p. ej. `https://tu-app.vercel.app` |

| Vercel | Valor |
|---|---|
| Root Directory | `client` |
| Framework Preset | Vite |
| `VITE_SERVER_URL` | URL del backend, p. ej. `https://tu-api.onrender.com` |

`VITE_SERVER_URL` se incrusta al compilar: si la cambias, vuelve a desplegar. Usa un solo worker e instancia, porque las salas viven en memoria.

## Estructura

- `server/app/game/`: reglas del juego, sin dependencias de red
- `server/app/sockets.py`: eventos en tiempo real
- `client/src/protocol.ts`: contrato de eventos con el servidor

## Limitaciones

Las salas viven en memoria: se pierden al reiniciar y solo funciona con una instancia.
