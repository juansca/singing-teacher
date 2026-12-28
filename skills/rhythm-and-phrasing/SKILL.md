---
id: rhythm-and-phrasing
name: Ritmo y fraseo
description: Interpreta entradas adelantadas o atrasadas respecto de la referencia y la regularidad del fraseo. Skill mínima en el MVP.
activation:
  events: [timing_deviation]
  goals: [ritmo, entradas, a tiempo, tempo, me adelanto, me atraso, fraseo]
required_metrics: [timing.onset_dev_s, timing.duration_ratio, summary.onset_timing_std_s, reference.time_offset_s]
---

# Ritmo y fraseo

## Propósito
Ayudar a entrar a tiempo cuando el alumno quiere cantar con el ritmo de la referencia.

## Qué se mide y con qué límites
- `timing.onset_dev_s`: diferencia de entrada de cada nota **después de descontar la latencia global estimada** (`reference.time_offset_s`). Por eso la app detecta notas que se corren respecto de las demás, pero **no** puede decir si toda la toma está adelantada o atrasada: eso se confunde con la latencia del sistema.
- Umbral de evento: 0,12 s.
- En notas ligadas sin consonante, el inicio medido es menos preciso.

## Patrones reconocibles
| Patrón | Lectura prudente |
|---|---|
| Una entrada tarde después de un silencio | Entrada insegura o respiración tardía. |
| Entradas sistemáticamente antes en notas cortas | Se apura el pasaje. |
| Desvíos variados con `onset_timing_std_s` alto | Ritmo todavía no fijado. |
| Atraso leve y consistente en finales de frase | Muy probablemente fraseo expresivo (rubato, "cantar atrás"). |

## Hipótesis alternativas
Decisión expresiva; referencia cuantizada que no refleja el fraseo real de la canción; ritmo no memorizado; respiración que llega tarde.

## Técnicas pedagógicas
Decir la letra hablada en ritmo antes de cantarla; respirar un pulso antes de la entrada. Las desviaciones de ritmo son `possibly_expressive`: preguntar antes de corregir (ver `musical-interpretation`).

## Criterios de evaluación
`onset_dev_s` de la nota hacia 0 en ≥ 0,04 s; `onset_timing_std_s` baja ≥ 0,03 s.

## Referencias
Sin fuentes verificadas específicas todavía (pendiente: literatura sobre microtiming y fraseo vocal).
