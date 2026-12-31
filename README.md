# Party Room 🍻

Juego de fiesta multijugador: una pantalla principal crea la sala y los demás entran desde su celular con un código de 4 letras. El host elige entre **Basta** (la ruleta de letras: por turnos se dice una palabra de la categoría y se bloquea su inicial, y el grupo puede reclamar "¡No vale!") y **¿Quién es más probable que...?** Cada ronda da 10 segundos para votar y 5 para ver los resultados. El host también puede unirse como jugador desde la sala de espera.

El host elige el nivel (normal, picante o mezclado) y si las preguntas son aleatorias o del grupo. En modo "del grupo", cada jugador puede escribir hasta 3 preguntas anónimas. El host puede activar "Más picante", que agrega retos de beso de dos o tres personas: viene apagado, cada elegido decide en su celular y quien pasa toma. Al final hay un resumen con quién tomó más, quién recibió más votos y varios títulos.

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

## Despliegue en Render

| Web Service (backend) | Valor |
|---|---|
| Root Directory | `server` |
| Build Command | `pip install -r requirements.txt` |
| Start Command | `uvicorn app.main:app --host 0.0.0.0 --port $PORT` |
| Health Check Path | `/health` |
| `ALLOWED_ORIGINS` | URL del frontend, p. ej. `https://tu-app.onrender.com` |

| Static Site (frontend) | Valor |
|---|---|
| Root Directory | vacío (raíz del repo) |
| Build Command | `npm install && npm run build` |
| Publish Directory | `client/dist` |
| `VITE_SERVER_URL` | URL del backend, p. ej. `https://tu-api.onrender.com` |
| Redirects/Rewrites | Source `/*`, Destination `/index.html`, Action `Rewrite` |

`VITE_SERVER_URL` se incrusta al compilar: si la cambias, vuelve a desplegar. Usa un solo worker e instancia, porque las salas viven en memoria.

## Estructura

- `server/app/game/`: reglas del juego, sin dependencias de red
- `server/app/sockets.py`: eventos en tiempo real
- `client/src/protocol.ts`: contrato de eventos con el servidor

## Limitaciones

Las salas viven en memoria: se pierden al reiniciar y solo funciona con una instancia.
