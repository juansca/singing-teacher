# Decisiones de arquitectura

Formato: decisión — motivo — qué la haría cambiar.

**D1. pYIN + YIN (librosa) para F0, sin redes neuronales.**
pYIN da sonoridad y resuelve octavas con robustez; su salida está cuantizada a 10 cents, así que se refina con YIN (interpolación parabólica). Medido con tonos sintéticos: error ≤ 3 cents entre A2 y A5, 0,2 s de cómputo para 7 s de audio. Rango de búsqueda 65–1500 Hz (Do2–Fa#6); las notas pegadas al límite se marcan como poco confiables en vez de informarse una octava abajo. CREPE/torchcrepe agregaría PyTorch (cientos de MB) sin una necesidad demostrada. *Cambiaría* si la validación con voces reales muestra errores de octava o mala respuesta con voces soplidas o con mucha pista filtrada.

**D2. Grabación en WAV sin comprimir desde el navegador (AudioWorklet).**
El canto es audio musical: se desactivan cancelación de eco, supresión de ruido y ganancia automática, y se evita la compresión. Además el backend no necesita ffmpeg. *Costo*: ~5 MB por minuto; aceptable para frases.

**D3. Alineación por línea de tiempo + latencia global, sin DTW.**
El alumno canta con la pista, así que la toma y la referencia comparten tiempo salvo una latencia. Estimar una sola latencia conserva la información rítmica; DTW la borraría. La latencia se busca entre −0,5 y +1,0 s y el alineador informa qué tan bien encajó: si la toma no se parece a la referencia (`reference.fit = dudosa`), las desviaciones contra ella no se usan para corregir. *Límite conocido*: no se puede distinguir "toda la toma atrasada" de la latencia del sistema; hace falta una calibración por dispositivo (pendiente). A capela, se prueba anclar la referencia en las primeras notas creíbles y se queda con el mejor encaje (un carraspeo previo no la descoloca).

**D4. Transporte: se prefieren octavas.**
Cantar una octava abajo no es un error. Solo se asume otro transporte si la diferencia mediana supera 1,2 semitonos respecto de la octava más cercana, con una penalización que exige que encaje claramente mejor. Así, quien canta todo 60 cents bajo con la pista se informa como bajo, no como "transportado".

**D5. Eventos con umbrales fijos y nombrados (`events.py`).**
25 cents para desvío del centro, 20 para deriva final, 150 para "otra nota", etc. Son provisorios y están en un solo lugar para revisarlos con docentes. Los cambios entre intentos por debajo del ruido de medición (8 cents en altura) se informan como `sin_cambio`.

**D6. La evaluación de una intervención es determinística.**
Cada intervención registra un objetivo (`metric`, `scope`, nota o frase, dirección). `evaluate_target` da el veredicto y los efectos colaterales. El LLM lo recibe; no lo estima. Es la respuesta al desafío "cómo saber objetivamente si la intervención funcionó".

**D7. Skills como archivos + catálogo de intervenciones en YAML.**
El conocimiento vive fuera del código y del prompt, editable por docentes. El prompt de sistema solo lleva el índice; el agente carga la skill que necesita. El catálogo es ejecutable (liga cada consigna a una métrica).

**D8. Salida estructurada y control de respaldo.**
El agente responde con un JSON de esquema fijo; cada observación declara su fuente (id de evento/nota) y `check_grounding` descarta las que no existan. Es una defensa contra observaciones inventadas, además del prompt.

**D9. Profesor básico por reglas.**
Permite usar y probar el ciclo completo sin credenciales, sirve de respaldo si la API falla, y fija un piso de comportamiento verificable. No conversa ni formula hipótesis nuevas; la interfaz lo señala.

**D10. Historial como transcripción en un único turno.**
Cada turno del profesor es un pedido nuevo con el contexto armado desde la base. Evita reenviar bloques de razonamiento entre turnos y mantiene estable (cacheable) el prefijo de sistema + herramientas.

**D11. SQLite + archivos locales.**
Un solo usuario, ejecución local. Postgres u almacenamiento de objetos no aportan nada todavía; SQLAlchemy permite migrar.

**D12. Búsqueda BM25 local para la base de conocimiento.**
Con 13 fichas, un índice léxico con peso extra para título y temas es suficiente y no agrega infraestructura. *Cambiaría* con una base de cientos de fichas o consultas muy parafraseadas.

**D13. Voz local (Piper + Whisper) con la del navegador como respaldo.**
Se evaluaron tres caminos: voces del sistema/navegador (gratis, sintéticas, sin voseo), voz neural local, y un proveedor pago. Se eligió la local: sin cuentas ni costo, nada sale de la máquina, y Piper tiene una voz argentina. Medido: primera oración en ~0,2 s y transcripción de una frase en ~1 s. *Contras*: ~600 MB de modelos; `piper-tts` es GPL-3.0 (es una dependencia opcional; importa si la aplicación se redistribuye, y cada voz tiene su propia licencia a revisar); la naturalidad es buena pero no la de los mejores servicios pagos. La prueba de reconocimiento se hizo con voz sintética, no con hablantes reales. Queda detrás de `VoiceProvider`, así que cambiar de motor es reemplazar una pieza.

**D13b. Conversación por turnos rápidos, no voz a voz en tiempo real.**
La API de Anthropic no tiene audio. Un modelo de voz en tiempo real de otro proveedor pasaría a ser el que conversa, desplazando al agente pedagógico y sus herramientas. Se prefirió conservar el agente y trabajar la sensación de conversación con manos libres, interrupción, respuestas habladas cortas y avisos de espera.

**D14. No se incluye la melodía de ninguna canción comercial.**
"Brindis" (o cualquier otra) se practica con el enlace de YouTube y una referencia que aporta el usuario. El repositorio no contiene audio, letras ni melodías protegidas; los datos de prueba son sintéticos y están rotulados.

**D15. Melodía de referencia desde el audio de la canción: Demucs + SwiftF0, opcional.**
El usuario sube el archivo de la canción y se extrae la voz del tramo del fragmento (`melody/extract.py`). Demucs `htdemucs` separa la voz y SwiftF0 mide la altura y segmenta en notas, que se redondean al semitono. Se eligió SwiftF0 y no el motor de D1 porque el stem separado trae restos de acompañamiento, el caso en que pYIN rinde peor en los benchmarks publicados; en la prueba propia (voz sintética sobre acordes y percusión) los dos empataron, con 99 % de los cuadros dentro de 50 cents de la voz sola. Es una dependencia opcional (`make melody`) porque trae PyTorch, que D1 evitaba. El uso es personal y de práctica, así que se dejó afuera lo que haría falta para una referencia revisada: aislar la voz principal de los coros, alinear la letra y un editor de corrección. La investigación está en `reports/Extracción de melodía cantada.md`. *Cambiaría* si con canciones reales la melodía se va a las armonías (sumar un modelo «karaoke») o si las notas salen mal partidas (usar la letra alineada).

**D16. Altura en vivo en el navegador, solo como guía.**
Mientras se graba, el carril de notas dibuja la voz sobre la referencia. La altura se estima en el navegador con YIN sobre cada bloque de 2048 muestras que ya entrega el worklet de grabación (`lib/livePitch.ts`, unas 23 estimaciones por segundo), sin dependencias nuevas. No reemplaza al análisis de D1: la toma se sigue midiendo en el backend y la devolución sale de ahí. La voz se lleva a la octava de la nota de referencia, igual que D4. *Cambiaría* si con voces reales el trazo salta de octava o llega tarde: bloques más chicos con solapamiento, o un modelo liviano en el worklet.

**D17. La melodía también se saca del video de YouTube, a pedido.**
Subir el archivo de la canción era un paso que nadie entiende: el video ya está ahí. Con «Sacar la melodía del video» el backend baja la pista de audio con `yt-dlp`, la guarda en `data/songs/` (para no bajarla por cada fragmento) y corre el mismo pipeline de D15; como es el mismo audio que el reproductor, no hay desfase que ajustar. Es uso personal y local: el audio no sale de la máquina ni entra al repositorio, pero bajarlo va contra los términos de uso de YouTube. YouTube rechaza descargas cada tanto (403), así que se reintenta hasta tres veces y, si hay `deno` o `node` instalado, `yt-dlp` usa el camino que YouTube soporta. *Cambiaría* si YouTube lo bloquea del todo (se suele arreglar actualizando `yt-dlp`): queda la subida del archivo como alternativa.

**D18. Las notas extraídas se ordenan antes de guardarlas.**
En una canción real la melodía salía más picada de lo que es: una nota sostenida partida en cada consonante, y notas cantadas un poco bajas (o cayendo al final de la frase) redondeadas al semitono vecino. `tidy_notes` une los pedazos de la misma nota separados por menos de 0,25 s, descarta chasquidos de menos de 60 ms y, cuando una nota quedó a más de 30 cents de cualquier semitono, elige entre sus dos vecinos el que más se canta en el fragmento. No supone una tonalidad ni toca las notas bien afinadas. Se probó subir `pitch_hold_ms` del segmentador y se descartó: da menos notas pero borra los pasajes rápidos. *Cambiaría* si en alguna canción mueve notas que estaban bien: bajar el umbral o sacar ese paso.

