# AI Vocal Coach

Un profesor de canto virtual para practicar canciones reales. Cantás un fragmento, un motor acústico mide lo que hiciste (afinación nota por nota, cómo sostenés, vibrato, ritmo), y un agente pedagógico interpreta esas mediciones, te propone **una** cosa concreta para probar y, cuando volvés a cantar, comprueba con datos si funcionó y adapta lo que sigue.

No es un karaoke con puntaje. El ciclo es:

**Observación → Hipótesis → Intervención → Nueva medición → Evaluación → Adaptación**

Complementa las clases con un profesor humano; no las reemplaza y no diagnostica nada sobre la salud de la voz.

## Arrancar

Requisitos: Python 3.11+ (o [uv](https://docs.astral.sh/uv/), que lo instala), Node 20+, auriculares y micrófono.

```bash
./scripts/setup.sh      # instala backend y frontend, crea .env
make dev                # http://localhost:3000  (API en http://localhost:8000/docs)
```

O con Docker: `docker compose up --build` (o `docker-compose up --build`). En el contenedor el profesor conversacional necesita `ANTHROPIC_API_KEY` en `.env`, porque no ve tu sesión de `ant`; la voz local funciona si ya corriste `make voice`, porque `data/` se monta como volumen.

La primera toma después de arrancar tarda unos segundos más: el estimador de afinación se compila al iniciar.

### El profesor: con LLM o en modo básico

- **Sin configurar nada** funciona el **modo básico**: reglas determinísticas que eligen el problema más claro, proponen un ejercicio del catálogo y evalúan el intento siguiente. No conversa.
- Para el **profesor conversacional** hacen falta credenciales de Anthropic. Alcanza con una de estas dos:
  - **Iniciar sesión con la CLI de Anthropic** (lo más cómodo en local; no hay que guardar ninguna clave):
    ```bash
    brew install anthropics/tap/ant   # si no la tenés
    ant auth login
    ant auth status                   # tiene que decir "Logged in"
    ```
    El backend detecta la sesión solo y la usa. No hace falta tocar `.env`.
  - **Una clave de API** en `.env` (`ANTHROPIC_API_KEY=sk-ant-...`). Si está definida, tiene prioridad sobre la sesión de `ant`. Es la opción para Docker, donde el contenedor no ve tu sesión local.

  Reiniciá el backend después de cambiar las credenciales. `GET /api/health` (y la pantalla de inicio) dicen en qué modo está. Por defecto usa `claude-opus-5-5` con razonamiento `high` (`LLM_MODEL`, `LLM_EFFORT`). Si la API falla, esa respuesta la da el profesor básico y la interfaz lo avisa.

### Voz: hablar con el profesor

El profesor puede hablarte y escucharte. Hay dos motores, y la interfaz usa el mejor disponible:

- **Voz local (recomendada)**: síntesis con [Piper](https://github.com/OHF-Voice/piper1-gpl) —hay una voz argentina, `es_AR-daniela-high`— y reconocimiento con Whisper, todo en tu máquina, sin cuentas ni costo. Ni tu voz ni el texto salen a internet.
  ```bash
  make voice        # instala las dependencias y descarga ~600 MB a data/models
  ```
  Para probar otras voces: `./scripts/setup_voice.sh --voices es_MX-claude-high es_ES-davefx-medium --sample "Hola, soy tu profe de canto."` genera un WAV de muestra por voz en `data/models/`. La voz se elige con `VOICE_TTS_VOICE` o desde la interfaz.
- **Voz del navegador**: si la voz local no está instalada, se usa la del navegador (suena más sintética y depende del navegador).

Con el **modo conversación** activado no hace falta tocar la pantalla: hablás, el profesor responde en voz alta, podés interrumpirlo hablando encima, y se queda callado mientras cantás. También entiende órdenes como "grabo", "otra vez" o "escuchar el fragmento".

La API de Anthropic no ofrece voz, así que Claude razona y la voz es una capa aparte.

## Cómo se usa

1. **Elegí la canción**: título y enlace de YouTube. Se reproduce con el reproductor oficial; la app solo baja su audio si le pedís que saque la melodía de ahí (ver el paso 3).
2. **Marcá un fragmento**: reproducí hasta donde empieza la frase, "Marcar inicio"; hasta donde termina, "Marcar fin".
3. **(Opcional pero recomendado) Cargá la melodía de referencia** del fragmento. Sin ella la app igual mide estabilidad, caídas al final de las notas, ataques y consistencia entre intentos, pero no puede decirte si las notas son las de la canción. Cinco formas:
   - **Sacarla del video** con «Sacar la melodía del video»: la app baja el audio del video de YouTube, separa la voz y saca las notas del fragmento, sin subir nada. Hay que instalarlo una vez con `make melody` y reiniciar el backend. Es una aproximación para practicar: escuchala con «Escuchar referencia» antes de usarla, y si hay coros fuertes puede irse a las armonías. El audio queda en `data/songs/` para no bajarlo de nuevo.
   - **Subir el audio de la canción** (`.mp3`, `.wav`, `.flac`, `.ogg`) en «Subir un archivo»: la app separa la voz del acompañamiento y saca las notas del fragmento. Hay que instalarlo una vez con `make melody` y reiniciar el backend. El archivo tiene que ser la canción completa; si en el video la canción empieza más tarde que en el archivo (una introducción, por ejemplo), poné esa diferencia en «Desfase con el video». Es una aproximación para practicar: escuchala con «Escuchar referencia» antes de usarla, y si hay coros fuertes puede irse a las armonías. El audio no se guarda.
   - Escribirla: `La3:1 Si3:0.5 r:0.5 Do#4:2` (o en cifrado, `A3:1 B3:0.5 r:0.5 C#4:2`) → nota:duración, `r` es silencio. Do4 es el Do central. Con BPM las duraciones son tiempos (negras); sin BPM, segundos. El "desfase" es cuántos segundos después del inicio del fragmento empieza la primera nota.
   - Subir un `.mid` o `.musicxml` (sin comprimir).
   - Grabar la melodía (cantada o tocada por vos o por tu profesor) y elegir "Usar esta toma como referencia".
4. **Ponete auriculares y grabá**. La canción arranca un par de segundos antes del fragmento y la grabación se corta sola al final. También podés grabar a capela. Mientras cantás, el carril de notas dibuja tu voz en vivo sobre la melodía de referencia: azul cuando estás en la nota, ámbar o rojo cuando te alejás (cantar una octava arriba o abajo cuenta como estar en la nota). Es una guía; la medición fina es la de la toma ya grabada.
5. **Mirá la curva y leé (o escuchá) al profesor**. El tramo del que habla queda resaltado. La consigna para el próximo intento queda a la vista.
6. **Cantá de nuevo**. El profesor te dice si la métrica que estaban trabajando mejoró, quedó igual o empeoró, y cambia de estrategia si hace falta. En "Comparar" ves los dos intentos superpuestos.

Podés hablarle: "Hoy quiero trabajar la afinación", "Mi profesor me pidió mejorar el apoyo respiratorio", "¿En qué mejoré respecto de la última sesión?". Hay dictado por voz y lectura en voz alta de las respuestas (por turnos, con la voz del navegador).

Sobre **Brindis** (la primera canción de prueba): pegá su enlace de YouTube y cargá la melodía del fragmento que quieras trabajar. El repositorio no incluye audio, letras ni melodías de canciones comerciales.

## Qué hay adentro

```
backend/vocalcoach/
  acoustics/     motor acústico: F0, notas, eventos, comparación entre intentos (sin dependencias web)
  melody/        melodía de referencia: texto, MIDI, MusicXML, grabación propia
  pedagogy/      carga de skills y fichas, búsqueda, selección de intervenciones
  agent/         herramientas del agente, profesor con LLM, profesor básico, control de respaldo
  progress/      modelo de habilidades a lo largo del tiempo
  storage/       base SQLite y archivos
  voice/         voz local: síntesis (Piper) y reconocimiento (Whisper)
  api/           FastAPI
backend/tests/   tests automáticos (motor, API, agente con modelo simulado)
backend/evals/   escenarios de evaluación del profesor
skills/          skills pedagógicas (SKILL.md + interventions.yaml) — editables por docentes
knowledge/       fichas de conocimiento con nivel de evidencia + bibliografía verificada
frontend/        Next.js + TypeScript
docs/            arquitectura, decisiones, plan, validación
data/            tus grabaciones y tu historial (no se versiona)
```

- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — cómo se separan percepción, conocimiento, razonamiento y evaluación; la representación numérica para el LLM.
- [docs/DECISIONS.md](docs/DECISIONS.md) — decisiones técnicas y sus motivos.
- [docs/PLAN.md](docs/PLAN.md) — etapas, criterios de aceptación, riesgos.
- [docs/VALIDATION.md](docs/VALIDATION.md) — qué se midió, cómo reproducirlo, plan de evaluación con docentes.

## Comandos

| | |
|---|---|
| `make dev` | backend + frontend |
| `make voice` | instala la voz local (Piper + Whisper) |
| `make melody` | instala la extracción de melodía desde el audio de una canción (Demucs + SwiftF0; trae PyTorch y baja ~80 MB de pesos la primera vez) |
| `make test` | tests automáticos |
| `make eval` | escenarios del profesor en modo básico, mostrando cada respuesta |
| `make eval-llm` | los mismos escenarios con el LLM real (necesita credenciales; consume créditos) |
| `cd backend && .venv/bin/python -m vocalcoach.cli toma.wav` | analizar un WAV desde la terminal (`--json` muestra lo que recibe el LLM) |

## Qué está verificado y qué no

Verificado con pruebas automáticas o corridas reproducibles (detalle en [docs/VALIDATION.md](docs/VALIDATION.md)):

- **Motor acústico**: 83 casos con señales sintéticas de parámetros conocidos, incluidos los 21 defectos que encontró una ronda de pruebas adversariales independientes.
- **Ciclo completo por la API**: canción → fragmento → referencia → toma → devolución → segunda toma → evaluación → comparación → progreso → borrado.
- **Profesor con el modelo real** (`claude-opus-5-5`): los 9 escenarios de evaluación; entre 10 y 40 s por devolución de una toma y 4–7 s por respuesta de conversación.
- **Interfaz**: las cuatro pantallas contra el backend real, en claro, oscuro y móvil; grabación y sincronización con el reproductor de YouTube con un micrófono simulado; modo conversación de punta a punta (escucha → transcribe → el profesor real responde → lo lee en voz alta → vuelve a escuchar).
- **Voz local**: síntesis y reconocimiento reales en ida y vuelta.
- **Docker**: las dos imágenes construyen y la aplicación levanta con `docker-compose up`.

**No verificado todavía — hace falta una persona:**

- Nadie cantó ni habló de verdad frente a esto. Todo el audio de prueba fue sintético: tonos para el canto y voz sintetizada para la conversación.
- Cómo suena la voz del profesor (se midió que se genera, no cómo se escucha) y si los umbrales para detectar que terminaste de hablar o que lo interrumpís funcionan en tu ambiente.
- Las órdenes de voz de una sola palabra ("grabo", "pausa"): con voz sintética se reconocieron 9–10 de 13. Las de varias palabras ("vamos de nuevo", "escuchar mi toma") anduvieron bien.
- Safari y Firefox, y la voz del navegador como respaldo.
- La calidad pedagógica fina de las devoluciones: eso lo tiene que juzgar un docente (plan en VALIDATION.md).

## Privacidad

Todo queda en tu máquina, en `data/`: la base SQLite, los WAV y los análisis. Lo único que sale es lo que se le envía al modelo cuando el profesor con LLM está activo: métricas del análisis y el texto de la conversación, **nunca el audio**. Con la voz local, lo que decís se transcribe en tu máquina; con la voz del navegador, el reconocimiento lo hace el navegador (en Chrome pasa por los servidores de Google). Desde la interfaz podés borrar el audio de una toma conservando sus métricas, una toma, una sesión, una canción, o todo ("Borrar todos mis datos").

## Límites que conviene conocer

- El motor acústico está validado con **señales sintéticas** de parámetros conocidos, no todavía con un conjunto de voces reales anotadas. Los umbrales (por ejemplo, 25 cents para marcar una nota) son provisorios.
- La afinación respecto de la canción depende de que la **referencia que cargues sea correcta** y esté bien ubicada en el tiempo.
- La melodía sacada del audio de una canción se probó con una voz sintética sobre un acompañamiento generado, no con canciones reales. El separador devuelve todas las voces juntas, así que con coros o dobles fuertes puede seguir a las armonías; las notas se redondean al semitono.
- El ritmo se mide nota por nota respecto del resto de la toma; no se puede saber si *toda* la toma está adelantada o atrasada, porque eso se confunde con la latencia del sistema. Si entrás más de un segundo tarde, o cantás algo que no se parece a la referencia, la app lo avisa y no corrige contra ella. Con auriculares Bluetooth conviene cable.
- Rango medido: de Do2 a Fa#6. Las notas de menos de ~0,15 s no se miden con confianza.
- Dos notas seguidas de la misma altura sin pausa se miden como una sola cuando no hay referencia.
- La app no mide la respiración ni puede afirmar causas corporales. Los indicadores de "brillo" describen el espectro, no la calidad de tu voz.
