# Arquitectura

## Principio: cuatro responsabilidades separadas

```
            audio (WAV)                                       texto / voz
                │                                                  ▲
                ▼                                                  │
┌──────────────────────────┐   VocalAnalysis v1.0    ┌─────────────────────────────┐
│ 1. PERCEPCIÓN ACÚSTICA   │ ──────────────────────► │ 3. RAZONAMIENTO PEDAGÓGICO  │
│ backend/vocalcoach/      │   (JSON tipado, por     │ agent/teacher.py            │
│   acoustics/             │    niveles de detalle)  │  · LLMTeacher (agente)      │
│ F0, energía, espectro →  │                         │  · BasicTeacher (reglas)    │
│ notas → eventos          │ ◄────── herramientas ── │ consulta datos, carga       │
└──────────────────────────┘        (toolbox.py)     │ skills, elige y registra    │
                ▲                                    │ una intervención            │
                │ compare.py                         └──────────────┬──────────────┘
                │ (determinístico)                                  │ consulta
┌──────────────────────────┐                         ┌──────────────▼──────────────┐
│ 4. INTERVENCIÓN Y        │                         │ 2. CONOCIMIENTO PEDAGÓGICO  │
│    EVALUACIÓN            │ ◄── objetivo medible ── │ skills/*/SKILL.md           │
│ Target → evaluate_target │     de cada             │ skills/*/interventions.yaml │
│ veredicto: mejoró /      │     intervención        │ knowledge/*.md              │
│ sin_cambio / empeoró /   │                         │ knowledge/bibliography.yaml │
│ no_medible               │                         │ (editable por docentes)     │
└──────────────────────────┘                         └─────────────────────────────┘
```

El LLM nunca calcula métricas ni decide si hubo mejora: **consulta** ambas cosas. Lo que sí hace es interpretar (hipótesis, prioridad, consigna, adaptación).

## Ciclo de una toma

1. La interfaz graba PCM con un AudioWorklet, arma un WAV y lo sube junto con `playback_offset_s` (qué momento del fragmento sonaba en t=0 de la grabación).
2. `POST /api/sessions/{id}/attempts` → `acoustics.pipeline.analyze` → se guarda el análisis completo en `data/analysis/{id}.json` y un resumen en la base.
3. `POST /api/sessions/{id}/messages {attempt_id}` → `agent.teacher.teacher_respond`:
   - si había una intervención activa para ese fragmento, se evalúa **antes** de llamar al modelo (`auto_evaluate` → `compare.evaluate_target`);
   - el agente recibe contexto + análisis en nivel resumen + esa evaluación, usa herramientas, y devuelve un `TeacherReply` estructurado;
   - `check_grounding` descarta observaciones cuya fuente no exista en los datos;
   - si el agente registró una intervención (`start_intervention`), el próximo intento se evaluará contra su objetivo.
4. La interfaz dibuja la curva, resalta los tramos de `reply.highlights`, muestra la consigna y, si hay, el veredicto del intento anterior.

## 1. Motor acústico (`backend/vocalcoach/acoustics/`)

| Módulo | Qué hace |
|---|---|
| `features.py` | F0 por frame con pYIN (sonoridad y octava) refinado con YIN (valor continuo), energía RMS, centroide y energía >2 kHz. 22,05 kHz, salto de 11,6 ms. |
| `notes.py` | Segmentación en notas sobre el contorno suavizado (no parte notas con vibrato); por nota: cents en ataque/centro/final, deriva, estabilidad lenta y rápida, vibrato (frecuencia, extensión, regularidad), energía, brillo, confianza. |
| `align.py` | Con referencia: estima latencia global (−0,5…+1,0 s) y transporte (prefiere octavas), asigna frames a cada nota escrita e informa la calidad del encaje (`reference.fit`). Las notas que caen fuera de lo grabado se marcan y no cuentan como faltantes. Sin DTW: deformar el tiempo escondería los errores de ritmo. |
| `events.py` | Convierte métricas en eventos localizables con umbrales explícitos. Marca `possibly_expressive` lo que suele ser decisión musical. |
| `compare.py` | Empareja notas entre intentos, calcula cambios con umbral de ruido por métrica y evalúa el objetivo de una intervención. |
| `pipeline.py` | Orquesta todo y arma `VocalAnalysis`. |
| `synth.py` | Señales sintéticas de parámetros conocidos, solo para pruebas. |

### Representación para el LLM (`schema.py`, versión 1.0)

Problema: una toma de 15 s son ~1300 frames; mandarlos es caro y el modelo razona mal sobre series crudas. Solución: cuatro niveles, pedidos a demanda.

| Nivel | Herramienta | Contenido | Tamaño típico |
|---|---|---|---|
| 1 Resumen | (viene en el contexto) / `get_audio_analysis` | calidad de señal, referencia, estadísticas globales, frases, **eventos**, índice de notas | 1–2 k tokens |
| 2 Frase | `get_phrase_analysis` | todas las notas de una frase con sus métricas | ~150 tokens/nota |
| 3 Nota | `get_note_detail` | una nota + serie reducida (≤24 puntos de cents y energía) | ~300 tokens |
| 4 Entre intentos | `compare_attempts`, `evaluate_intervention_result` | cambios por métrica con veredicto | ~300 tokens |

Decisiones de diseño de la representación:
- **Cada nota se describe en tres tramos** (ataque, centro, final) en lugar de un promedio: "bajó al final" y "entró desde abajo" son hechos distintos de "está baja".
- **Los eventos son hechos, no diagnósticos**: descripción factual, evidencia numérica, severidad (magnitud), confianza, y `possibly_expressive`.
- **Todo tiene tiempo** (`start_s`, `end_s`) e id (`n4`, `e2`, `p1`): el agente puede señalar el momento y la interfaz resaltarlo.
- **Confianza en cada nivel**: calidad global de la señal, calidad del encaje con la referencia, confianza por nota (con marcas como `fuera_de_rango` o `posible_error_de_octava`), y el evento `low_confidence` que reemplaza a los correctivos cuando la medición no es fiable.
- **La base de la desviación es explícita** (`deviation_basis`: `reference` o `nearest_semitone`) para que el agente no confunda "entre dos notas" con "nota incorrecta".

Niveles epistémicos (el esquema y el prompt los mantienen separados): 1 medición directa · 2 característica derivada · 3 interpretación musical · 4 hipótesis pedagógica (solo el agente) · 5 causa fisiológica (nunca se afirma).

## 2. Conocimiento (`skills/`, `knowledge/`)

- **Skill** = `SKILL.md` (propósito, activación, métricas requeridas, patrones, hipótesis alternativas, técnicas, precauciones, criterios de evaluación, referencias) + `interventions.yaml` (catálogo ejecutable).
- **Intervención** = consigna para el alumno + qué eventos atiende + **objetivo medible** (`metric`, `scope`, `goal`) + qué probar después según el resultado (`follow_ups`). Es lo que hace que las skills no sean documentación decorativa: el objetivo se liga a una nota concreta y se evalúa solo.
- **Ficha de conocimiento** = afirmaciones con nivel de evidencia y fuentes; `bibliography.yaml` dice, por fuente, si el registro está verificado y cuánto de lo que afirmamos pudo leerse en su resumen. La búsqueda es BM25 local (13 fichas no justifican embeddings).
- `pedagogy/selection.py` implementa de forma determinística las reglas de la skill `intervention-selection` (no repetir lo que falló, seguir `follow_ups`, empezar por lo simple).

## 3. Agente (`backend/vocalcoach/agent/`)

- `toolbox.py`: 15 herramientas en tres familias marcadas en su descripción — **DATOS** (no interpretan), **CONOCIMIENTO**, **ACCIÓN**.
- `teacher.py`: `LLMTeacher` (ciclo manual de herramientas contra la API de Anthropic, salida estructurada con JSON Schema) y `BasicTeacher` (reglas; permite usar la app sin credenciales y probar la capa determinística).
- `reply.py`: `TeacherReply` = mensaje + resaltados + observaciones con fuente + hipótesis con alternativas + principio + próximo paso. `check_grounding` valida cada fuente contra el análisis.
- `llm.py`: adaptador del SDK. El profesor depende de una interfaz mínima (`LLMClient.create`), por eso los tests usan un modelo simulado.

El historial se le pasa al modelo como transcripción dentro del turno; el prompt de sistema y las herramientas son estables y se cachean.

## 4. Memoria y progreso

- `storage/db.py` (SQLite): perfil, canciones, fragmentos, referencias, sesiones, intentos (con resumen y conteo de eventos), intervenciones (objetivo, veredicto, resultado), mensajes.
- `progress/skill_model.py`: tendencias por dimensión, dificultades recurrentes (generales o de una canción) y efectividad de cada intervención. Lee solo resúmenes guardados: está desacoplado del diagnóstico.
- Privacidad: se puede borrar el audio de una toma conservando sus métricas, una toma, una sesión, una canción, o todo (`DELETE /api/data`). `data/` no se versiona.

## 5. Canciones, YouTube y referencia melódica

- Reproducción: solo el reproductor oficial (IFrame Player API). No se descarga, extrae ni analiza audio de YouTube.
- La melodía de referencia es un recurso aparte (`melody/reference.py`): notas escritas a mano, MIDI, MusicXML sin comprimir, o una grabación propia/autorizada ya analizada. Se guarda en tiempos relativos al inicio del fragmento.
- Sin referencia, el sistema lo declara (`reference.available = false`, `reference.note`) y trabaja lo que sí puede medir.

## 6. Voz

Dos cosas distintas que no se mezclan:

- **El canto** se graba como audio musical (sin cancelación de eco, supresión de ruido ni ganancia automática) y va al motor acústico. Nunca pasa por reconocimiento de voz.
- **La conversación** con el profesor es habla: micrófono con procesamiento de voz activado → transcripción → texto al agente → respuesta → síntesis.

`backend/vocalcoach/voice/` implementa la voz local:

| Pieza | Motor | Medido en este equipo (Apple Silicon, CPU) |
|---|---|---|
| Síntesis | Piper (ONNX). Voz por defecto `es_AR-daniela-high` (argentina) | primera oración lista en ~0,2 s; `es_AR` ~3× tiempo real, las voces medianas ~35× |
| Reconocimiento | faster-whisper, modelo `small` (configurable) | ~1,1 s por frase corta (`base`: ~0,5 s) |

`voice/text.py` prepara el texto para ser leído (el cifrado `E4` se dice "mi", los símbolos se expanden) y lo parte en oraciones: la interfaz pide el audio de a una oración y empieza a reproducir apenas llega la primera. El reconocimiento usa un filtro de actividad de voz para no "transcribir" silencio como frases inventadas.

En el frontend, `lib/voice.ts` define `VoiceProvider` con dos implementaciones: la local (endpoints `/api/voice/*`) y la del navegador (Web Speech API) como respaldo. Encima de eso, el **modo conversación** es una máquina de estados escuchando → pensando → hablando, con detección de fin de frase, interrupción al hablar encima, suspensión automática mientras se canta o suena la canción, y órdenes de voz que se resuelven localmente.

Por qué no un modelo de voz en tiempo real (voz a voz): la API de Anthropic no ofrece audio (comprobado contra la lista de modelos de la cuenta el 15/11/2026), y usar el de otro proveedor pondría a otro modelo a conversar en lugar del agente pedagógico. La latencia que queda es la del razonamiento del agente (8–20 s), que se cubre con respuestas habladas más cortas y avisos de espera, no con otra arquitectura de voz.

## Stack

FastAPI + SQLAlchemy/SQLite + librosa/numpy/scipy (Python 3.12) · Next.js + TypeScript sin librerías de UI ni de gráficos · API de Anthropic (`claude-opus-5-5` por defecto, configurable) · Docker Compose con dos servicios. Las decisiones y sus motivos están en [DECISIONS.md](DECISIONS.md).
