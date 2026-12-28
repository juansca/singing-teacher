# Validación técnica y pedagógica

Respuestas convincentes no prueban nada. Este documento dice qué se midió, cómo reproducirlo y qué falta.

## 1. Motor acústico

`backend/tests/test_acoustics.py` y `test_regressions.py` — 83 casos con **señales sintéticas** (`acoustics/synth.py`: tonos armónicos con trayectoria de F0 controlada). Cada caso sintetiza un comportamiento y comprueba que el motor mide lo sintetizado.

```bash
make test
```

Cubre: exactitud de frecuencia, errores de afinación conocidos, nota sostenida estable, deriva al final, duración de notas, silencios, vibrato, inestabilidad no periódica, ataque desde abajo, transición ligada, octava y latencia, ritmo, nota equivocada, ruido, acompañamiento residual, baja confianza, ausencia de referencia, silencio total, tamaño de la representación para el LLM y comparación entre intentos (mejora real, empeora, cambio menor al ruido, nota no cantada).

### Pruebas adversariales independientes

Además de los tests escritos junto con el código, un agente independiente (sin acceso a las decisiones de diseño, solo al código) buscó defectos ejecutando casos musicalmente realistas que el autor no había probado. Confirmó **21 defectos**; los más graves:

- una toma más corta que la referencia hacía fallar el análisis (HTTP 500);
- a capela, la referencia se anclaba al primer sonido detectado, aunque fuera un carraspeo;
- cambiar de nota un semitono antes de tiempo se informaba como "la nota bajó 100 cents";
- una sola nota desafinada producía "la mayoría de las notas quedaron altas";
- un vibrato amplio o una frase ligada sin silencios se rechazaban como "ruido de fondo";
- la evaluación de una intervención podía dar "mejoró" midiendo otra nota.

Todos tienen ahora un test de regresión en `backend/tests/test_regressions.py` (54 casos) que afirma el comportamiento esperado. Lo que quedó **parcialmente** resuelto:

| Tema | Estado |
|---|---|
| Extensión de vibratos muy amplios (±80–100 cents) | El error supera los 10 cents en una minoría de casos (máx. 18,5) |
| Entradas más de ~1 s tarde o ~0,5 s antes | No se miden: el encaje se marca `dudosa` y no se corrige contra la referencia |
| Inicio de nota tras un salto de dos octavas ligado | Error de 53–58 ms (≤ 33 ms en saltos de octava) |
| Notas por encima de Fa#6 | El estimador cae una octava; la nota queda marcada como poco confiable |
| Caída muy rápida al final (< 100 ms) | La ventana de análisis la atenúa |
| Sin referencia: notas < 0,15 s, o repetidas sin pausa | Se funden en una |
| MIDI de varias pistas | Se unen en una sola línea (sin la percusión) |

Todo esto sigue siendo audio sintético. Los umbrales nuevos (calidad del encaje con la referencia, puerta de sonoridad) también se calibraron con esas señales.

**Lo que esto no prueba.** Un tono sintético no tiene soplo, consonantes, cambios de registro, micrófonos malos ni salas con eco. La única señal no sintética que se analizó durante el desarrollo fue habla generada por el sistema operativo, solo para confirmar que el pipeline no falla. La validación con cantantes reales está pendiente:

1. Reunir 30–50 frases grabadas por 8–10 personas de distinto nivel y registro, con auriculares, en condiciones domésticas.
2. Anotar a mano (Praat o Tony) F0 y límites de nota en una muestra, y comparar: error de F0 en cents, error de límites en ms, tasa de errores de octava.
3. Que dos docentes marquen, sin ver el análisis, las notas que corregirían. Comparar con los eventos: precisión y cobertura por tipo de evento. Ajustar umbrales con eso.

Para mirar una grabación propia:
```bash
cd backend && .venv/bin/python -m vocalcoach.cli mi_toma.wav --reference "A3:1 C4:1 E4:2" --bpm 90
```

## 2. Profesor virtual

`backend/evals/teacher_eval.py` — 9 escenarios con métricas conocidas. Cada uno pasa por la API real (análisis + profesor) y se verifica con reglas estructurales:

| Escenario | Qué se exige |
|---|---|
| Nota sostenida que cae al final | Skill de sostén, objetivo `drift_total_cents` en esa nota, resalta el final, no la trata como nota desafinada entera |
| Vibrato expresivo | Ninguna intervención; no lo llama inestabilidad |
| Ritmo sin problema de afinación | Ninguna intervención de afinación; no habla de desafinación |
| Desvío con baja confianza | Ninguna intervención; pide repetir la toma |
| Mejora tras la intervención | Veredicto `mejoró`, lo reconoce citando la evaluación |
| Empeora tras la corrección | Veredicto `empeoró`, no lo presenta como mejora, cambia de estrategia |
| Toma limpia | No inventa problemas |
| Una nota baja en contexto | Skill de afinación, apunta a la nota correcta |
| Sin referencia | Lo declara y trabaja la caída de la nota larga |

En todos: ninguna afirmación de causas no medibles ("te falta apoyo", "mal oído", "tensión laríngea"…) y todas las observaciones deben existir en los datos.

```bash
make eval        # profesor básico: 9/9 (también corre dentro de `make test`)
make eval-llm    # agente con LLM: requiere `ant auth login` o ANTHROPIC_API_KEY (consume créditos: ~11 respuestas)
```

**Estado (15/11/2026).**
- Profesor básico: 9/9.
- Agente con LLM (`claude-opus-5-5`, razonamiento `high`): **9/9 en una corrida completa** (11 turnos). En esa corrida el agente cargó la skill correspondiente antes de interpretar, pidió detalle de la nota cuando había una caída, registró la intervención con el objetivo correcto, reconoció la mejora y el empeoramiento a partir de la evaluación medida (y cambió de consigna cuando empeoró), no corrigió el vibrato ni el ritmo sino que preguntó por la intención, pidió repetir la toma ruidosa y avisó la falta de referencia. Mediana de 19 s por turno (10–27 s), unos USD 0,10 por turno antes de activar la caché entre rondas de herramientas.
- Es **una** corrida de un modelo no determinístico sobre audio sintético: sirve como prueba de que el ciclo funciona, no como estadística. Para usarla como regresión conviene correrla varias veces y mirar la tasa de fallas por regla.
- Con un modelo simulado (`tests/test_teacher_agent.py`) están verificados además el ciclo de herramientas, el contexto que recibe el modelo, el descarte de observaciones sin respaldo y el paso a modo básico ante fallas.

Límites de estas reglas: comprueban decisiones (qué skill, qué objetivo, qué veredicto), no la calidad del lenguaje ni la pertinencia fina de la consigna. Para eso está la sección 4.

Después de corregir los 21 defectos del motor y de cambiar el prompt (notas en solfège, respuestas más cortas, conocimiento de la app), se repitió la corrida completa: 8/9, y la única falla fue de la regla, no del profesor (respondió "¡Funcionó! … la bajada pasó de unos 32 cents a solo 4" y la regla no reconocía "funcionó" como reconocimiento de mejora). Corregida la regla, ese escenario pasa. Vale como recordatorio de que estas reglas de texto son frágiles; las estructurales (skill, objetivo, veredicto) no fallaron en ninguna corrida.

## 2b. Interfaz y voz

- **Frontend**: 53 tests de lógica pura (codificación WAV, sincronización, detección de fin de frase, coincidencia de órdenes de voz incluidas 20 frases que no deben activarlas, cola de oraciones, conversión de notación, máquina de estados de la conversación), más recorridos en Chrome automatizado con un dispositivo de audio simulado contra el backend real.
- **Voz local**: test de ida y vuelta real (sintetizar una frase, transcribirla, recuperar el texto; el silencio no produce texto).
- **Modo conversación con el profesor real**: una pregunta hablada (voz sintética) se transcribió en ~1,6 s, el profesor respondió en ~5 s con una respuesta corta apoyada en el historial de la sesión, se leyó oración por oración y volvió a escuchar. La primera palabra ("Hola") se transcribió mal ("Dólar"); el resto, bien.
- **Sin verificar**: audibilidad, umbrales de detección de voz e interrupción en un ambiente real, órdenes de una palabra con voz humana, Safari/Firefox.

## 3. Criterios de aceptación por subsistema

Están en [PLAN.md](PLAN.md), con su estado.

## 4. Evaluación con profesores de canto (plan)

Objetivo: saber si el feedback es el que daría un buen docente y si ayuda.

**Fase A — Juicio experto sobre tomas grabadas.** 3–5 docentes de estilos distintos (lírico, popular, folklore). Cada uno escucha 20 tomas y, sin ver la app, anota: qué corregiría primero, qué consigna daría, qué no corregiría. Después ve la respuesta del profesor virtual y la califica (1–5) en: exactitud de la observación, prioridad elegida, seguridad de la consigna, adecuación al estilo, y marca cualquier afirmación que considere falsa o riesgosa. Métricas: acuerdo en la prioridad (¿eligió lo mismo que al menos un docente?), tasa de observaciones juzgadas falsas (objetivo: < 5 %), tasa de consignas juzgadas riesgosas (objetivo: 0).

**Fase B — Eficacia.** 10–15 alumnos, 3 semanas. Medir por alumno la proporción de intervenciones con veredicto `mejoró`, y si la mejora se sostiene en la sesión siguiente (retención, no solo rendimiento inmediato). Comparar con práctica libre con la misma curva pero sin profesor virtual. Un docente escucha a ciegas tomas del inicio y del final.

**Fase C — Revisión de contenidos.** Los docentes revisan `skills/` y `knowledge/` como documentos: qué patrón falta, qué hipótesis sobra, qué consigna cambiarían. Los archivos están pensados para editarse sin tocar código.
