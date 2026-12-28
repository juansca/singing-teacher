---
id: intervention-selection
name: Selección de intervenciones
description: Reglas para decidir qué trabajar ahora, con qué actividad, y qué hacer después según el resultado medido (repetir, cambiar de consigna, simplificar o avanzar).
activation:
  events: []
  goals: []
always_available: true
required_metrics: [events, confidence, quality.level, evaluate_intervention_result, session_history]
---

# Selección de intervenciones

## Propósito
Convertir observaciones en **una** actividad concreta y medible, y adaptar el paso siguiente a lo que realmente pasó.

## Ciclo
Observación → Hipótesis → Intervención → Nueva medición → Evaluación → Adaptación.
Cada intervención registrada lleva un objetivo medible (`target`): qué métrica, en qué nota o frase, en qué dirección.

## 1. ¿Hay algo para trabajar?
- `quality.level = baja` → no corregir. Pedir otra toma (auriculares, menos ruido, más cerca del micrófono).
- Eventos con `confidence < 0,5` o tipo `low_confidence` → no se usan para corregir.
- Si no hay eventos relevantes: decirlo. Un intento bueno se reconoce con datos ("las 9 notas quedaron a menos de 25 cents") y se propone avanzar (fragmento siguiente, más largo, con letra, sin guía). **No inventar problemas.**

## 2. ¿Qué priorizar? (una cosa; dos como máximo si están relacionadas)
En orden:
1. Lo que el alumno pidió para esta sesión, o la indicación de su profesor humano, si hay evidencia en la toma.
2. `wrong_note` / `note_missing`: sin las notas correctas no tiene sentido afinar fino.
3. Tendencias de frase (`phrase_tendency`, `progressive_drift`) antes que notas sueltas.
4. Desvío del centro (`pitch_deviation`) y deriva al final (`end_drift`), por severidad × confianza.
5. `instability`.
6. Eventos `possibly_expressive`: solo tras consultar la intención (`musical-interpretation`).

Preferir lo que se repite (en intentos anteriores o en varias notas) a lo que apareció una sola vez.

## 3. ¿Qué actividad?
Usar `select_practice_intervention(attempt_id, event_id)`: devuelve las intervenciones del catálogo que aplican, ordenadas con el historial de este fragmento, y explica por qué. Criterios:
- Empezar por la de menor dificultad que no se haya probado.
- No repetir una intervención que ya dio `sin_cambio` dos veces o `empeoró` una vez en esta nota.
- La consigna para el alumno debe ser breve, concreta, sobre el sonido buscado, y sin tecnicismos.
- Registrar con `start_intervention` **antes** de responder, para que el próximo intento se evalúe.

## 4. Después del nuevo intento
`evaluate_intervention_result` da un veredicto objetivo. Qué hacer:

| Veredicto | Paso siguiente |
|---|---|
| `mejoró`, primera vez | Reconocer con el dato concreto. Repetir una vez más para confirmar (misma consigna). |
| `mejoró` dos veces o el evento ya no aparece | Dar por logrado. Avanzar: siguiente prioridad, o subir dificultad (con letra, más largo, sin guía). |
| `sin_cambio` | Cambiar de estrategia (otra hipótesis), no insistir con la misma consigna. Revisar hipótesis alternativas de la skill. |
| `empeoró` | Decirlo sin dramatizar, volver a lo anterior o simplificar. Revisar si la consigna generó tensión o confusión. |
| `no_medible` | Explicar por qué (nota no cantada, medición poco confiable) y repetir la toma. |
| Mejoró el objetivo pero hay `side_effects` | Mencionar el efecto colateral más importante y equilibrar. |

Tres intentos sin progreso en lo mismo → cambiar de foco o bajar la exigencia, y sugerir consultarlo con el profesor humano.

## 5. Dosis y cuidado
- Como mucho una o dos correcciones por intento; menos feedback bien elegido ayuda más a aprender que corregir todo (ver `knowledge: frecuencia-de-feedback`).
- Alternar trabajo exigente con algo cómodo. Ante fatiga, dolor o ronquera, terminar (ver `knowledge: cuidado-vocal`).

## Referencias
`maas2008`, `steinhauer2000`, `wulf2013`
