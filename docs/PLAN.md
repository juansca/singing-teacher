# Plan por etapas, criterios de aceptación y riesgos

Estado al 15/11/2026. "Verificado" significa que hay un test automático o una corrida reproducible que lo comprueba; el detalle está en [VALIDATION.md](VALIDATION.md).

## Etapa 1 — Investigación y arquitectura ✅
- Contrato de datos versionado (`VocalAnalysis` 1.0), arquitectura del agente, estrategia de medición: [ARCHITECTURE.md](ARCHITECTURE.md), [DECISIONS.md](DECISIONS.md).
- Bibliografía verificada fuente por fuente: `knowledge/bibliography.yaml`, [bibliography_verification.md](bibliography_verification.md).

## Etapa 2 — Motor acústico ✅ (con señales sintéticas) · ⏳ (con voces reales)
| Criterio de aceptación | Estado |
|---|---|
| F0 de un tono limpio con error ≤ 3 cents (A2–A5; hasta 4 cents en Do6) | Verificado |
| Desvíos conocidos contra referencia medidos con ±4 cents | Verificado |
| Nota estable de 3 s sin eventos; duración ±60 ms | Verificado |
| Deriva al final detectada como `end_drift`, sin marcar la nota entera | Verificado |
| Vibrato (5,6 Hz, ±50 cents) medido ±0,2 Hz / ±8 cents y no tratado como error | Verificado |
| Silencios y frases identificados; duraciones ±60 ms | Verificado |
| Con ruido a 15 dB SNR, error ≤ 8 cents; con 0 dB, baja la confianza y no hay eventos correctivos | Verificado |
| Con un acorde de fondo a −20 dB, error ≤ 10 cents | Verificado |
| Cantar una octava abajo y 0,22 s tarde no genera errores falsos (latencia admitida: −0,5…+1,0 s) | Verificado |
| Fuera de esa ventana, o si la toma no se parece a la referencia, el encaje se marca dudoso y no se corrige | Verificado |
| Una toma más corta que la referencia se analiza; las notas no grabadas no cuentan como faltantes | Verificado |
| Los 21 defectos de las pruebas adversariales tienen test de regresión | Verificado (ver VALIDATION.md) |
| Problema de ritmo sin problema de afinación se informa como tal | Verificado |
| Mismo comportamiento con grabaciones de cantantes reales | **Pendiente** (requiere grabaciones con anotación) |

## Etapa 3 — Profesor inteligente ✅
| Criterio | Estado |
|---|---|
| Herramientas separadas en datos / conocimiento / acciones, con contratos tipados | Verificado |
| 6 skills cargables por el agente; 17 intervenciones con objetivo medible | Verificado |
| Toda fuente citada en fichas e intervenciones existe en la bibliografía verificada | Verificado |
| Ciclo de herramientas, contexto y salida estructurada correctos | Verificado con modelo simulado |
| Observaciones sin respaldo se descartan | Verificado |
| Si el LLM falla, responde el profesor básico y lo avisa | Verificado |
| 9 escenarios de evaluación pasan con el profesor básico | Verificado |
| Los mismos 9 escenarios pasan con el LLM real | Verificado en una corrida (`claude-opus-5-5`, 15/11/2026). `make eval-llm` |

## Etapa 4 — Aplicación interactiva ✅ (con micrófono simulado) · ⏳ (con una persona)
| Criterio | Estado |
|---|---|
| Abrir la app, crear una canción con un enlace de YouTube, marcar un fragmento | Verificado en navegador automatizado |
| Reproducir con el reproductor oficial y grabar sincronizado (cuenta previa, corte automático, `playback_offset_s`) | Verificado con micrófono simulado |
| Ver la curva de afinación con la referencia, los tramos resaltados y la devolución | Verificado contra el profesor real |
| Repetir, ver el veredicto de la intervención y comparar dos tomas | Verificado |
| Vista simple y técnica, notación Do Re Mi / C D E, claro, oscuro y móvil | Verificado |
| Modo conversación por voz (escuchar, responder, interrumpir, órdenes, silencio al cantar) | Verificado con voz sintética; umbrales sin probar en un ambiente real |
| Lo mismo con una persona, micrófono real y auriculares | **Pendiente** |

## Etapa 5 — Adaptación y memoria ✅ (base)
| Criterio | Estado |
|---|---|
| Se guardan sesiones, intentos, métricas, intervenciones y resultados | Verificado |
| El profesor no repite una consigna que empeoró el resultado | Verificado |
| Progreso por dimensión, dificultades recurrentes y efectividad de intervenciones | Implementado; verificado con dos tomas, falta probarlo con historial largo |
| Objetivos e indicaciones del profesor humano persisten entre sesiones | Verificado |

## Etapa 6 — Validación integral ⏳
Recorrido completo por API con audio sintético: verificado. Recorrido con micrófono, YouTube y LLM reales: lo tiene que hacer una persona (ver "Cómo probarlo" en el README).

## Riesgos y dependencias externas

| Riesgo | Impacto | Mitigación / estado |
|---|---|---|
| El motor solo está validado con tonos sintéticos | Las voces reales tienen soplo, consonantes, registros y ruido que los tonos no tienen: puede haber eventos falsos | Confianza por nota, umbrales conservadores, `python -m vocalcoach.cli` para inspeccionar tomas reales. Plan de validación con grabaciones anotadas en VALIDATION.md |
| La pista se filtra al micrófono (sin auriculares) | F0 contaminado | Aviso en la interfaz, `quality.warnings`, baja de confianza. No hay separación de fuentes (decisión deliberada) |
| Latencia variable entre reproductor y grabación | Desfase de la referencia | Se estima por toma (−0,5…+1,0 s); fuera de eso el encaje se marca dudoso y no se corrige. Con Bluetooth conviene cable igual |
| La referencia melódica la carga el usuario | Si está mal, todo se mide contra algo incorrecto | El agente sospecha de la referencia cuando casi todo da el mismo desvío (skill `pitch-accuracy`); vista previa sonora de la referencia |
| El LLM puede sobre-interpretar | Diagnósticos o causas no medibles | Prompt con niveles epistémicos, observaciones con fuente validada, lista de afirmaciones prohibidas en la evaluación |
| Umbrales pedagógicos provisorios | Correcciones de más o de menos | Centralizados en `events.py` y `compare.py`; revisar con docentes |
| Dependencia de la API de Anthropic | Sin red o sin crédito no hay agente | Profesor básico de respaldo |
| Web Speech API | Soporte desigual entre navegadores | Interfaz `VoiceProvider`; el texto siempre funciona |
| Términos de YouTube | — | Solo reproductor oficial; sin descarga ni análisis del audio |

## Lo que sigue (fuera del MVP)
1. Validación con voces reales y ajuste de umbrales.
2. Calibración de latencia por dispositivo (para medir adelanto/atraso global).
3. Skills `breath-management`, `vocal-dynamics`, `vocal-timbre` (hoy solo hay indicadores espectrales sin interpretación).
4. Segmentación de notas repetidas de igual altura (por rearticulación de energía) y detección de glissandos sin referencia.
5. Modo de práctica de memoria melódica (escuchar → repetir) con medición de intervalos.
6. Voz en tiempo real.
