# Pipeline práctico "archivo de audio → melodía cantada de referencia" y su uso para evaluar al alumno (estado a diciembre 2026)

> Notas de investigación. Fecha de consulta de todas las fuentes: 2026-12-28. Los metadatos de repositorios (licencia SPDX, último push, archivado) se obtuvieron de la API pública de GitHub (`api.github.com/repos/<owner>/<repo>`) ese día; se cita la URL del repo. "Hecho documentado" = lo dice una fuente primaria (README, código, patente, paper). "Comunidad" = foros/wikis. Lo que no pude verificar está en *Gaps*, no en *Cited Findings*.

---

## 1. Pipelines open-source que ya hacen "canción → melodía vocal / notas"

### Takeaway
El patrón dominante en 2026 es siempre el mismo: **separar la voz (Demucs / modelos UVR-MDX-Roformer) → estimar f0 monofónico sobre el stem vocal (antes CREPE, hoy SwiftF0 o RMVPE) → segmentar en notas (alineando con sílabas de Whisper o con un HMM) → corrección humana**. El proyecto más cercano al caso de uso es **UltraSinger** (MIT, activo); los pipelines de SVC/SVS (RVC, DiffSinger) aportan la receta más probada para f0 limpio (RMVPE + corrección manual de MIDI), y todos los proyectos serios asumen que el resultado automático necesita revisión.

### Cited Findings

**UltraSinger (el más directo)**
- Repo `rakuri255/UltraSinger`: licencia MIT, último push 2026-12-16, no archivado, 583 estrellas, 46 issues abiertos — [GitHub](https://github.com/rakuri255/UltraSinger).
- Qué hace: genera automáticamente UltraStar.txt, MIDI y notas a partir de un audio/video local o un link de YouTube; también puede "re-pitchear" un UltraStar.txt existente. Metadatos desde tags o MusicBrainz (`--metadata_source auto|tags|musicbrainz`) — [README](https://raw.githubusercontent.com/rakuri255/UltraSinger/main/README.md).
- Separación: Demucs, variantes `htdemucs|htdemucs_ft|htdemucs_6s|hdemucs_mmi|mdx|mdx_extra|mdx_q|mdx_extra_q`, default `htdemucs`; se desactiva con `--disable_separation` — [README](https://raw.githubusercontent.com/rakuri255/UltraSinger/main/README.md).
- Transcripción/alineación de letra: Whisper (default `large-v2`), VAD `--whisper_vad_method pyannote|silero`, modelo de alineación configurable `--whisper_align_model`; la silabación (hyphenation) "simplemente parte" la palabra y puede no coincidir con cómo se canta — [README](https://raw.githubusercontent.com/rakuri255/UltraSinger/main/README.md).
- Pitch: hoy usa **SwiftF0** ("faster and more accurate than CREPE"), rango 46.875–2093.75 Hz. Versiones anteriores dependían de `crepe==0.0.13` (metadatos de dependencias en ecosyste.ms y forks en Hugging Face) — [README](https://raw.githubusercontent.com/rakuri255/UltraSinger/main/README.md); [ecosyste.ms](https://awesome.ecosyste.ms/projects/github.com%2Frakuri255%2FUltraSinger).
- Post-proceso musical: `--quantize_to_key` activado por defecto para "Remove pitch slides and out-of-key notes" — [README](https://raw.githubusercontent.com/rakuri255/UltraSinger/main/README.md).
- Salidas: UltraStar.txt, MIDI, partitura vía MuseScore (`--musescore_path`), gráficos (`--plot`); calcula un puntaje "simple" y uno "accurate" del propio resultado — [README](https://raw.githubusercontent.com/rakuri255/UltraSinger/main/README.md).
- Hardware: Python 3.12 recomendado; GPU sólo NVIDIA/CUDA ("no CUDA device for macOS"); Whisper large necesita ">8GB VRAM"; hay `--force_cpu` / `--force_whisper_cpu`; requiere ffmpeg en PATH — [README](https://raw.githubusercontent.com/rakuri255/UltraSinger/main/README.md).
- Madurez declarada por el autor: "still under development", "Not all options working now!" — [README](https://raw.githubusercontent.com/rakuri255/UltraSinger/main/README.md).
- Nota legal del propio proyecto: "You should only use it on Creative Commons licensed songs." — [README](https://raw.githubusercontent.com/rakuri255/UltraSinger/main/README.md).

**Otros generadores de UltraStar (ecosistema USDX / Vocaluxe / Performous)**
- Flujo manual comunitario clásico: reunir medios, marcar letra y sílabas a mano, fijar altura y duración por sílaba, generar el .txt — [guía comunitaria vía búsqueda](https://groups.google.com/g/geartfambtructel/c/MoI-5rlkQQw); formato oficial versionado (v1.1.0 vigente) en [usdx.eu/format](https://usdx.eu/format).
- `ultrastar-pitch` (PyPI): automatiza la detección de pitch en proyectos UltraStar; usa Spleeter para aislar la voz y reporta que rinde mejor con la voz aislada — [libraries.io](https://libraries.io/pypi/ultrastar-pitch).
- `UltraStarKaraokeMaker` (USKMaker): YouTube/audio local → Demucs → pitch por sílaba con SwiftF0 → silabación con pyphen → marca notas largas como "golden" — [README](https://raw.githubusercontent.com/walterfr/UltraStarKaraokeMaker/main/README.en.md).
- `UltraStarAutoPitch`: recomienda aislar la voz antes (Audacity con versión instrumental o servicio online) — [GitHub](https://github.com/HansiMcKlaus/UltraStarAutoPitch).
- Yass Reloaded: editor **manual** (metadatos, letra, edición de notas con conciencia de pitch, forma de onda) — [docs](https://doubledee73.github.io/Yass-Reloaded/editor/overview.html).
- Repos de los juegos: USDX GPL-2.0 (push 2026-12-25) — [GitHub](https://github.com/UltraStar-Deluxe/USDX); Vocaluxe GPL-3.0 (push 2026-12-28) — [GitHub](https://github.com/Vocaluxe/Vocaluxe); Performous (licencia no estándar según API, push 2026-12-28) — [GitHub](https://github.com/performous/performous); AllKaraoke MIT (push 2026-12-28, 275 estrellas) — [GitHub](https://github.com/Asvarox/allkaraoke).
- Nightingale (karaoke desde cualquier canción): usa Demucs + WhisperX (letra, no melodía) — [ecosyste.ms](https://awesome.ecosyste.ms/projects/github.com%2Frzru%2Fnightingale).

**nomadkaraoke / karaoke-gen (generador de videos de karaoke)**
- MIT, push 2026-12-27 — [GitHub](https://github.com/nomadkaraoke/karaoke-gen). Pipeline: separación ("MDX and Demucs models", vía `audio-separator`, local o API remota) → transcripción con timestamps por palabra (AudioShake recomendado; alternativa Whisper local con whisper-timestamped) → corrección contra letras online (Genius, Spotify, Musixmatch) → **revisión humana en UI** → render de video. **No extrae melodía/pitch** — [README](https://raw.githubusercontent.com/nomadkaraoke/karaoke-gen/main/README.md).
- Backend cloud documentado: Cloud Run + Firestore + GCS; separación en Cloud Run Jobs con GPU L4; local: "CUDA-capable GPU or Apple Silicon CPU recommended" — [README](https://raw.githubusercontent.com/nomadkaraoke/karaoke-gen/main/README.md).
- `python-audio-separator` (el wrapper de modelos UVR que usa): MIT, push 2026-12-24, 1599 estrellas — [GitHub](https://github.com/nomadkaraoke/python-audio-separator).

**Pipelines de datos de SVC/SVS (RVC, So-VITS-SVC, DiffSinger)**
- RVC: MIT, push 2026-12-28, ~39.8k estrellas — [GitHub](https://github.com/RVC-Project/Retrieval-based-Voice-Conversion-WebUI). Incluye separación voz/instrumental con modelos UVR5; RMVPE es el método de f0 por defecto, con alternativas pm, harvest, crepe, fcpe — [referencia CLI RVC](https://docsearch.algolia.com/mcp/docs/repo/rvc-project/retrieval-based-voice-conversion).
- Preproceso RVC (forks tipo Applio): slicing por silencios, escritura a sample rate original y a 16 kHz (resampler soxr_vhq), high-pass opcional; features HuBERT de 256 dim desde los wav 16 kHz — [preprocess.py](https://huggingface.co/spaces/kiuuiro/applio/raw/main/rvc/train/preprocess/preprocess.py); [training tips](https://huggingface.co/NeoPy/RVC/blob/main/docs/en/training_tips_en.md).
- So-VITS-SVC: AGPL-3.0, **archivado**, último push 2023-11-11 — [GitHub](https://github.com/svc-develop-team/so-vits-svc).
- DiffSinger (openvpi): Apache-2.0, push 2026-11-19 — [GitHub](https://github.com/openvpi/DiffSinger). MakeDiffSinger (BSD-3-Clause, push 2026-11-23): `estimate_midi.py` infiere "a rough note value for each word" y advierte "You have to refine the MIDI sequences, otherwise the pitch predictor will not be accurate"; recomienda RMVPE ("a more accurate NN-based pitch extraction algorithm") y edición manual con **SlurCutter**; `correct_cents.py` corrige desafinación en cents — [README variance](https://github.com/openvpi/MakeDiffSinger/blob/main/variance-temp-solution/README.md).
- SOME (Singing-Oriented MIDI Extractor): extractor de MIDI basado en NN del ecosistema DiffSinger; MIT, push 2026-03-07, 711 estrellas — [GitHub](https://github.com/openvpi/SOME). SOFA (alineador forzado para canto): MIT, push 2026-09-02 — [GitHub](https://github.com/qiuqiao/SOFA).
- RMVPE: repo original `Dream-High/RMVPE` Apache-2.0 (push 2024-01-25) — [GitHub](https://github.com/Dream-High/RMVPE); el fork con pesos que usa DiffSinger, `yxlllc/RMVPE`, **no declara licencia** — [GitHub](https://github.com/yxlllc/RMVPE).

**Herramientas clásicas (MIR académico)**
- MELODIA (Salamon & Gómez, vamp plugin, extracción de melodía predominante sobre la mezcla polifónica): licencia binaria gratuita **no comercial** de la UPF; uso en entornos de producción (interno o externo) prohibido sin licencia comercial aparte; fines permitidos "non-commercial internal research and validation and educational purposes only" — [licencia en Zenodo](https://zenodo.org/records/1289780); [mirror SoundSoftware](https://code.soundsoftware.ac.uk/projects/pmhd/embedded/MELODIA_01-_01License_8txt.html); [anuncio 2012](https://www.auditory.org/postings/2012/784.html).
- `audio_to_midi_melodia` (Salamon; script MELODIA → MIDI): sin licencia declarada, último push 2020-04-03 (**sin mantenimiento**) — [GitHub](https://github.com/justinsalamon/audio_to_midi_melodia).
- Essentia (incluye PredominantPitchMelodia y wrappers de CREPE): AGPL-3.0, push 2026-11-18 — [GitHub](https://github.com/MTG/essentia); ver licencias en §3.
- Tony (Mauch, Cannam, Bittner, Fazekas, Salamon, Dai, Bello, Dixon, "Computer-aided Melody Note Transcription Using the Tony Software: Accuracy and Efficiency", TENOR 2015): herramienta interactiva para corregir melodías extraídas automáticamente de grabaciones **monofónicas**; usa pYIN (Mauch & Dixon, ICASSP 2014) y un estimador de notas que es "Viterbi decoding of an HMM" sobre el pitch track; el paper mide tiempo de anotación sobre 96 grabaciones — [sonicvisualiser.org/tony](https://sonicvisualiser.org/tony); [proyecto pYIN](https://code.soundsoftware.ac.uk/projects/pyin). Repo `sonic-visualiser/tony` GPL-2.0, último push 2024-07-11 — [GitHub](https://github.com/sonic-visualiser/tony); plugin `c4dm/pyin` GPL-2.0 — [GitHub](https://github.com/c4dm/pyin).
- Omnizart (transcripción general, incluye vocal): MIT, push 2026-05-31, 2011 estrellas — [GitHub](https://github.com/Music-and-Culture-Technology-Lab/omnizart).
- Spotify Basic Pitch (Bittner et al., "A Lightweight Instrument-Agnostic Model for Polyphonic Note Transcription and Multipitch Estimation", ICASSP 2022): Apache-2.0; genera MIDI con pitch bends; "works best on one instrument at a time"; baja todo a mono y remuestrea a 22050 Hz; trae modelo en TensorFlow, CoreML, TFLite y ONNX (CoreML por defecto en macOS); "For Mac M1 hardware, we currently only support python version 3.10"; último push 2025-11-13 — [GitHub](https://github.com/spotify/basic-pitch). Port TS `basic-pitch-ts`: Apache-2.0, último push **2023-05-23** — [GitHub](https://github.com/spotify/basic-pitch-ts).
- Songle (Goto, Yoshii, Fujihara, Mauch, Nakano, "Songle: A Web Service for Active Music Listening Improved by User Contributions", ISMIR 2011, pp. 311–316): estima automáticamente estructura, beats, **línea melódica (f0 vocal)** y acordes de canciones de la web, y como "los errores son inevitables" ofrece interfaz de corrección por usuarios cuyos arreglos se comparten — [paper ISMIR](https://archives.ismir.net/ismir2011/paper/000014.pdf).

**Separadores (sólo como componente)**
- `facebookresearch/demucs`: MIT, **archivado**, último push 2024-04-24; el fork del autor `adefossez/demucs` sigue activo (push 2026-10-26) — [GitHub FB](https://github.com/facebookresearch/demucs); [GitHub adefossez](https://github.com/adefossez/demucs).
- UVR GUI: push 2026-12-18, licencia no estándar según API, 1648 issues abiertos — [GitHub](https://github.com/Anjok07/ultimatevocalremovergui). Spleeter: MIT, push 2026-10-28 — [GitHub](https://github.com/deezer/spleeter). ZFTurbo Music-Source-Separation-Training: MIT, push 2026-12-28 — [GitHub](https://github.com/ZFTurbo/Music-Source-Separation-Training).

### Inferences
- Ningún proyecto abierto ofrece "melodía de referencia lista para evaluar" sin revisión: UltraSinger cuantiza a la tonalidad por defecto (pierde glissandi y notas fuera de escala), MakeDiffSinger exige refinamiento manual, Songle y Tony existen precisamente para corregir. Para una app docente conviene planificar desde el día uno un **editor piano-roll de corrección** (rol que cumplen Tony / SlurCutter / Yass).
- La alineación con sílabas (Whisper → notas por sílaba) es lo que convierte un contorno f0 en "notas cantables"; es la parte más frágil de UltraSinger (silabación ingenua). Para evaluar afinación basta el contorno f0 + segmentación por estabilidad de pitch; para UI tipo karaoke hace falta la letra alineada.
- El cambio CREPE → SwiftF0/RMVPE en UltraSinger, USKMaker, RVC y DiffSinger indica consenso práctico de la comunidad sobre qué trackers funcionan mejor en voz separada con residuos de acompañamiento.
- MELODIA (y `PredominantPitchMelodia` en Essentia) quedan descartados para un producto comercial salvo licencia; además el enfoque "saliencia sobre la mezcla" fue reemplazado por "separar + f0 monofónico".

### Gaps
- No pude leer issues concretos de UltraSinger (la búsqueda no devolvió ninguno y la API de GitHub me limitó); las debilidades reportadas por usuarios (octavas erróneas, notas espurias en coros/armonías) quedan **sin verificar**.
- AllKaraoke: no encontré documentación primaria de su conversor (el README no está en la ruta raw habitual). Según mi conocimiento previo importa UltraStar .txt hechos por la comunidad y no extrae melodía; **no verificado en esta sesión**.
- No verifiqué herramientas propias de Vocaluxe/Performous (p.ej. Performous Composer) ni el editor con pitch-detection de UltraStar Play.
- No confirmé la licencia exacta de los pesos de RMVPE ni de los modelos UVR/MDX/Roformer individuales (ver §3).
- Stacks tipo Moises/Lalal: son productos cerrados; ver §2.

---

## 2. Cómo lo hacen los productos comerciales (lo públicamente documentado)

### Takeaway
En los juegos y apps comerciales con catálogo licenciado la melodía de referencia es **autorada por humanos** (MIDI/charting, a veces con asistencia automática) y el micrófono se compara contra esas notas; lo único documentado de extracción automática a escala es la patente de **Smule** que genera pitch tracks agregando por crowdsourcing las interpretaciones de muchos usuarios. No encontré ningún producto comercial que documente públicamente "subí cualquier mp3 y te extraigo la melodía para evaluarte".

### Cited Findings

**Harmonix (Karaoke Revolution, Rock Band)**
- Karaoke Revolution (2003): el algoritmo filtraba la voz para hallar la fundamental y "compared the filtered signal to a musical instrument digital interface (MIDI) note from the original song" — David Kushner, "The Making of The Beatles: Rock Band", IEEE Spectrum, 31-ago-2009 — [IEEE Spectrum](https://spectrum.ieee.org/the-making-of-the-beatles-rock-band).
- The Beatles: Rock Band: se automatizó lo posible pero "its sound engineers still arranged the gems by hand"; las armonías usan "dynamic part assignment" (el software asigna el pitch de cada cantante a una de hasta tres líneas vocales en cada instante) — [IEEE Spectrum](https://spectrum.ieee.org/the-making-of-the-beatles-rock-band).
- Patente Harmonix sobre visualización de letra y pistas vocales: US8449360B2 "Displaying song lyrics and vocal cues" — [Google Patents](https://patents.google.com/patent/US8449360B2).
- Formato: las voces y armonías de Rock Band son pistas MIDI dedicadas — [referencia de formatos de chart](https://thenathannator.github.io/GuitarGame_ChartFormats/Chart-File-Formats/mid-format/Tracks/Vocals).
- (Comunidad, customs de RB3) El charting vocal es manual: un MIDI puede servir de base pero "casi cada sílaba" requiere edición; se colocan tubos sólo donde hay vocal clara; el puntaje depende sólo del pitch — [RhythmGamingWorld: Vocals Charting PSA](https://rhythmgamingworld.com/?p=396016); [Dry Vox Authoring](https://rhythmgamingworld.com/?p=388732); [question about MIDI files](https://rhythmgamingworld.com/?p=391822).
- Rock Band 3 incorporó tecnología de iZotope para detección/corrección de pitch — [MusicRadar](https://www.musicradar.com/news/tech/rock-band-3-gets-izotope-pitch-correction-257529).

**SingStar (Sony London Studio)**
- Nació de un proyecto de investigación de detección de pitch del departamento de prototipos; la frecuencia de la voz entrante se mide por DSP (FFT) y se compara con datos de referencia almacenados; la pantalla muestra barras de pitch objetivo y puntúa pitch y timing — [Wikipedia: SingStar](https://en.wikipedia.org/wiki/SingStar); [Game Developer, GDC Europe 2005](https://gamedeveloper.com/business/postcard-from-gdc-europe-2005-i-singstar-i---that-s-entertainment).

**Smule**
- Patente US10460711B2 "Crowd sourced technique for pitch track generation" (Smule, Inc.; inventores Stefan Sullivan, John Shimmin, Dean Schaffer, Perry R. Cook; prioridad 13-jul-2016; concedida 29-oct-2019); continuación US11900904B2 — [Google Patents US10460711](https://patents.google.com/patent/US10460711); [US11900904](https://patents.google.com/patent/US11900904).
- Motivación declarada: "it can be a daunting task to generate and maintain a content library that includes vocal pitch tracks"; "automated and/or semi-automated techniques are desired for production of musical scoring content, including pitch tracks" — [US10460711](https://patents.google.com/patent/US10460711).
- Método: muchas capturas vocales (decenas/centenas) contra la misma pista → alineación temporal → pitch por frame con **YIN** (pitch + confianza) → **histograma ponderado por confianza** entre intérpretes por frame → **HMM entrenado con canciones que ya tienen pitch track MIDI, decodificado con Viterbi** → segmentación en notas/eventos MIDI; se usa como guía visual, objetivo de pitch-correction y para calificar — [US10460711](https://patents.google.com/patent/US10460711).
- Centro de ayuda de Smule: "Smule's producers add pitch lines to each song…; this feature is not currently available for users adding songs to the Songbook" (artículo sin fecha); los usuarios suben pista de acompañamiento sin voz y sincronizan letra — [Smule Help](https://smule.zendesk.com/hc/en-us/articles/360001425546-Adding-a-Song-to-the-Songbook).

**Apps de enseñanza**
- Yousician (voz): sólo declara que su reconocimiento de sonido escucha la voz y da feedback en tiempo real de timing y precisión; no describe algoritmos ni el origen de las melodías — [yousician.com/voice](https://www.yousician.com/voice).
- Simply Sing (Simply, ex JoyTunes): detecta tu tipo de voz y cambia la tonalidad de cada canción a tu rango (ajustable), puntúa pitch y timing en porcentaje; una reseña de usuario reporta pitch incorrecto y desfasaje — [hellosimply.com](https://hellosimply.com/simply-sing); [American Songwriter](https://americansongwriter.com/simply-sing-review/); [App Store](https://apps.apple.com/us/app/id1592900217).
- Singing Carrots: los usuarios pagos **suben un archivo MIDI** para crear ejercicios de afinación; sugiere conseguir MIDIs online o crearlos con MuseScore — [docs Singing Carrots](https://singingcarrots.com/docs/singing-carrots-custom-singing-exercises/).
- Otras apps (Vocal Pitch, Singing Tutor, MIDI Karaoke, WarmUpp) también parten de MIDI/KAR importado como guía melódica — [Vocal Pitch](https://apps.apple.com/us/app/vocal-pitch/id6755984405); [Singing Tutor](https://apps.apple.com/lu/app/singing-tutor/id598406045); [MIDI Karaoke](https://apps.apple.com/us/app/midi-karaoke/id1645562614); [WarmUpp](https://apps.apple.com/in/app/warmupp/id1371056480).
- Patente de Harmony Helper (US10249209, "Real-time pitch detection for creating, practicing and sharing of musical harmonies"): separa el algoritmo de pitch en tiempo real (feedback) del de transcripción a notas (offline), con análisis distintos — [Justia](https://patents.justia.com/patent/10249209).

**Streaming / separación**
- Spotify Karaoke (2022): muestra letra y atenúa la voz original; reportes de 2022 dicen que puntúa precisión, pero Tom's Guide no encontró la versión con puntaje disponible en las canciones probadas — [Tom's Guide](https://www.tomsguide.com/how-to/how-to-use-spotify-karaoke).
- Moises: empezó (hackathon nov-2019) con "an open-source model created by a research team in France"; antes del lanzamiento iOS (fines de 2020) ya tenía modelo propietario entrenado con datos propios (música licenciada + grabaciones de sus músicos); >20 presets de stems; detecta tonalidad, acordes, compás; >60 M de usuarios; equipo ~100 (artículo del 9-jun-2025). No documenta extracción de melodía vocal ni export a MIDI de la voz — [Apple Developer](https://developer.apple.com/articles/moises/); [moises.ai/features](https://moises.ai/features).

**Patentes históricas de puntaje de karaoke (sólo títulos verificados)**
- US5889224 "Karaoke scoring apparatus analyzing singing voice relative to melody data"; US6326536 "Scoring device and method for a karaoke system"; US8626497 "Automatic marking method for karaoke vocal accompaniment" — [US5889224](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/5889224); [US6326536](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/6326536); [US8626497](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/8626497).
- La literatura académica excluye las patentes de karaoke por carecer de fundamento teórico/validación (survey de dos Santos & Masiero citando a Tsai & Lee) — [arXiv:2601.12153](https://arxiv.org/abs/2601.12153).

### Inferences
- "Melodía de referencia = dato autorado" es la norma industrial; el valor diferencial (y el riesgo) de la app propuesta es justamente automatizarlo sobre audio arbitrario. La calidad percibida competirá contra charts hechos a mano.
- La receta de Smule (muchos f0 ruidosos → histograma ponderado por confianza → HMM/Viterbi → notas) es trasladable a un solo tema usando **varios trackers / varias separaciones** como "multitud" (ensemble), y a futuro usando las tomas de los propios alumnos como señal de corrección.
- La separación "tracker en tiempo real ≠ transcriptor offline" (Harmony Helper) es el diseño razonable: precisión máxima offline para la referencia, latencia mínima para el micrófono.
- La transposición automática al rango del alumno (Simply Sing) es una función de producto esperada; implica que la referencia debe almacenarse como notas/f0 transponibles, no sólo como audio.

### Gaps
- Yousician, Vanido, Sing Sharp, Erol Singer's Studio: no encontré patentes, blogs de ingeniería ni papers sobre cómo obtienen sus melodías. Es razonable suponer contenido autorado/licenciado, pero es **especulación**.
- SingStar: no encontré fuente primaria que diga explícitamente que las notas se autoraban a mano (es lo que se asume en la comunidad).
- Melodyne (DNA), Chordify, Lalal.ai: sin fuentes consultadas sobre melodía vocal; Melodyne exporta notas detectadas a MIDI según mi conocimiento previo, **no verificado**.
- Apple Music Sing: no encontré documentación técnica.
- No revisé reivindicaciones (claims) ni estado legal de las patentes citadas.

---

## 3. Stack de software: opciones, runtimes, licencias y hardware

### Takeaway
Todo el pipeline offline corre en un laptop Apple Silicon o un servidor modesto: la separación es el único paso pesado (GPU/MPS deseable, minutos en CPU), mientras que los trackers modernos (SwiftF0, PESTO) son órdenes de magnitud más rápidos que el tiempo real en CPU y exportables a ONNX/navegador. Los riesgos están en las **licencias**: Essentia (AGPL) y sus modelos (CC BY-NC-SA), MELODIA (no comercial), PESTO (LGPL), aubio (GPL) y sobre todo los **pesos** de separación (Demucs con estatus ambiguo; varios Roformer CC-BY-NC-SA).

### Cited Findings

**Trackers de f0 (componentes)**
- SwiftF0: código MIT (push 2026-12-19); dependencias duras sólo numpy + onnxruntime; trabaja a 16 kHz con frames de 16 ms; rango 46.875–2093.75 Hz; confianza por frame (sonoro si ≥0.5); "180 times real time on a single laptop CPU core"; streaming con 176 ms de lookahead; incluye `segment_notes` (segmentación en notas, `pitch_hold_ms` default 80) y export MIDI; demo 100 % en navegador con ONNX Runtime Web — [GitHub](https://github.com/lars76/swift-f0). En su benchmark declara el mayor F1 de pitch de 19 trackers, "statistically tied with RMVPE" (afirmación de los autores) — [GitHub](https://github.com/lars76/swift-f0).
- Discrepancia a notar: el paper (Nieradzik, "SwiftF0: Fast and Accurate Monophonic Pitch Detection", arXiv:2508.18440, 2025) reporta 95 842 parámetros y ~42× más rápido que CREPE en CPU; el README actual dice 14 386 parámetros — [arXiv](https://arxiv.org/abs/2508.18440); [GitHub](https://github.com/lars76/swift-f0). (Probable versión más nueva del modelo; no confirmado.)
- Advertencias de uso de SwiftF0: no normaliza nivel (escalar grabaciones con pico < −35 dBFS); "reports any pitched sound, not only voices" — detecta la música de fondo cuando la voz calla; sugiere compuerta por `loudness_db` — [GitHub](https://github.com/lars76/swift-f0).
- CREPE (Kim, Salamon, Li, Bello, ICASSP 2018): repo MIT, último push 2024-08-19; el modelo está entrenado a 16 kHz y remuestrea cualquier entrada — [GitHub](https://github.com/marl/crepe); [README](https://raw.githubusercontent.com/marl/crepe/master/README.md). ~22 M de parámetros — [arXiv SwiftF0](https://arxiv.org/abs/2508.18440).
- torchcrepe: MIT, último push 2025-05-16; modelos `tiny`/`full`; límite superior 2006 Hz; decodificación Viterbi por defecto — [GitHub](https://github.com/maxrmorrison/torchcrepe).
- penn / FCNF0++ (Morrison et al., "Cross-domain Neural Pitch and Periodicity Estimation", arXiv:2301.12258): MIT, último push 2025-04-02; ejemplo con hop 10 ms, fmin 30, fmax 1000, decoders `argmax|pyin|viterbi`, `interp_unvoiced_at=.065`; preentrenado en MDB-stem-synth y PTDB; advierte que Viterbi es lento (decoder rápido `torbi` sólo en rama `dev`) — [GitHub](https://github.com/interactiveaudiolab/penn).
- PESTO (Riou et al., "PESTO: Real-Time Pitch Estimation with Self-Supervised Transposition-Equivariant Objective", TISMIR 8(1):334–352, 2025; precursor ISMIR 2023): **LGPL-3.0**, último push 2025-10-15; ~130k parámetros; latencia "less than 10 ms"; VQT streamable con convoluciones cacheadas; modo `streaming=True`; export TorchScript y ONNX (ONNX "~0.7 ± 0.03 ms inference", requiere manejo manual de caché); un único checkpoint entrenado en **MIR-1K**; con paso 10 ms procesa "~12 times faster than real-time" vs. 12 minutos de CREPE en el mismo archivo — [arXiv:2508.01488](https://arxiv.org/abs/2508.01488); [GitHub](https://github.com/SonyCSLParis/pesto).
- FCPE: MIT, último push 2025-10-14 — [GitHub](https://github.com/CNChTu/FCPE). `onnxcrepe`: MIT, último push **2022-10-27** (abandonado) — [GitHub](https://github.com/yqzhishen/onnxcrepe).
- aubio (C, YIN/YINFFT etc.): **GPL-3.0**, push 2026-04-10 — [GitHub](https://github.com/aubio/aubio); `aubiojs` (WASM): MIT el wrapper, último push 2023-08-17 — [GitHub](https://github.com/qiuxiang/aubiojs).
- pitchy (JS, McLeod Pitch Method, pensado para tiempo real tipo afinador): 0BSD, push 2026-12-09 — [GitHub](https://github.com/ianprime0509/pitchy); [npm](https://www.npmjs.com/package/pitchy).
- ml5.js: `ml5-library` (la versión clásica) último push 2024-10-11; `ml5-next-gen` activo (2026-12-08); licencia propia no estándar — [ml5-library](https://github.com/ml5js/ml5-library); [ml5-next-gen](https://github.com/ml5js/ml5-next-gen).

**Librerías Python de soporte (licencias verificadas vía API)**
- librosa ISC — [GitHub](https://github.com/librosa/librosa); torchaudio BSD-2-Clause — [GitHub](https://github.com/pytorch/audio); python-soundfile BSD-3-Clause — [GitHub](https://github.com/bastibe/python-soundfile); audioread MIT — [GitHub](https://github.com/beetbox/audioread); mir_eval MIT — [GitHub](https://github.com/mir-evaluation/mir_eval); pretty_midi MIT — [GitHub](https://github.com/craffel/pretty-midi); music21 BSD-3-Clause — [GitHub](https://github.com/cuthbertLab/music21); ONNX Runtime MIT — [GitHub](https://github.com/microsoft/onnxruntime); pedalboard (Spotify) **GPL-3.0** — [GitHub](https://github.com/spotify/pedalboard); madmom licencia no estándar (revisar) — [GitHub](https://github.com/CPJKU/madmom).

**Licencias problemáticas para una app comercial**
- Essentia: disponible bajo "Affero GPLv3, for non-commercial applications"; licencia comercial a pedido (MTG-UPF); modelos preentrenados bajo **CC BY-NC-SA 4.0** "for non-commercial use" (o licencia propietaria a pedido); algunos algoritmos arrastran terceros (FFTW, NNLS Chroma GPL; Chromaprint LGPL) — [Essentia licensing](https://essentia.upf.edu/licensing_information.html). essentia.js también AGPL-3.0 (push 2025-12-10) — [GitHub](https://github.com/MTG/essentia.js).
- El wrapper de CREPE en Essentia exige entrada a 16 kHz ("Other sample rates will lead to an incorrect behavior") — [Essentia PitchCREPE](https://essentia.upf.edu/reference/std_PitchCREPE.html).
- MELODIA: no comercial (ver §1) — [Zenodo](https://zenodo.org/records/1289780).
- Pesos de Demucs: el código es MIT, pero el estatus de los **pesos** no está claro: hay una discusión abierta en Hugging Face preguntando si la etiqueta `license: mit` de los pesos HTDemucs es intencional, porque el autor antes habría indicado términos de sólo-investigación ligados a MUSDB — [HF discussion](https://huggingface.co/adefossez/HTDemucs/discussions/1). Un tercero (proyecto unblend) afirma que no identificó una concesión de licencia explícita para los pesos HTDemucs (entrenados con MUSDB18-HQ + material propietario) y etiqueta modelos BS-RoFormer / Mel-Band RoFormer como **CC-BY-NC-SA-4.0** — [unblend model artifacts](https://huggingface.co/Ryan5453/unblend).
- So-VITS-SVC es AGPL-3.0 y está archivado — [GitHub](https://github.com/svc-develop-team/so-vits-svc). Tony / pYIN vamp son GPL-2.0 — [tony](https://github.com/sonic-visualiser/tony); [pyin](https://github.com/c4dm/pyin).

**On-device / navegador**
- ONNX Runtime Web con WebGPU: disponible "out-of-box" en Chrome y Edge recientes (Windows, macOS, Android, ChromeOS), en Firefox detrás de flag y en Safari Technology Preview (según la página de documentación); se importa `onnxruntime-web/webgpu` y se pide `executionProviders: ['webgpu']`; recomienda mantener tensores en GPU (IO binding); WASM sigue siendo buena opción para modelos muy livianos — [ONNX Runtime docs](https://onnxruntime.ai/docs/tutorials/web/ep-webgpu.html).
- Demucs en navegador: `demucs-web` (MIT, push 2026-11-12; backends WebGPU y WASM, 4 stems, sin servidor) — [GitHub](https://github.com/timcsy/demucs-web); `demucs-js` reporta ~3× tiempo real con WebGPU (anecdótico) — [GitHub](https://github.com/bakkot/demucs-js); varios exports ONNX de htdemucs fallan en el provider WebGPU (STFT/ISTFT en grafo, ScatterND, ConstantOfShape) y requieren re-export — [HF monteslu/htdemucs-ft-webgpu](https://huggingface.co/monteslu/htdemucs-ft-webgpu); `demucs-rs` (WASM+WebGPU) es notablemente más lento que su CLI nativo — [GitHub](https://github.com/nikhilunni/demucs-rs); `demucs-onnx` en PyPI — [PyPI](https://pypi.org/project/demucs-onnx/).
- `demucs.cpp` (C++): MIT, push 2026-11-06 — [GitHub](https://github.com/sevagh/demucs.cpp); `free-music-demixer` (demo WASM temprana) está **archivado** — [GitHub](https://github.com/sevagh/free-music-demixer).
- Basic Pitch: modelos CoreML/TFLite/ONNX incluidos (ver §1) — [GitHub](https://github.com/spotify/basic-pitch).
- Micrófono en navegador: un ejemplo con AudioWorklet acumula bloques de 128 muestras hasta 4096 antes de estimar (≈85 ms de piso de latencia a 48 kHz); el enfoque de pico de FFT falla en notas graves — [pitchlite (ecosyste.ms)](https://awesome.ecosyste.ms/projects/github.com%2Fsevagh%2Fpitchlite); [dev.to](https://dev.to/sendotltd/why-your-web-audio-tuner-sucks-at-low-notes-and-what-to-use-instead-of-fft-391h).
- UltraSinger en macOS: sin aceleración GPU (sólo CUDA) — [README](https://raw.githubusercontent.com/rakuri255/UltraSinger/main/README.md). karaoke-gen sí recomienda "Apple Silicon CPU" para proceso local — [README](https://raw.githubusercontent.com/nomadkaraoke/karaoke-gen/main/README.md).

### Inferences
- **Reparto sugerido**: (a) servidor o laptop (Python): decodificación ffmpeg → separación (Demucs/Roformer vía `audio-separator`, GPU/MPS) → f0 offline (SwiftF0 o RMVPE, + cross-check) → notas → almacenamiento; (b) cliente (navegador/móvil): tracker en tiempo real del micrófono (pitchy/MPM o PESTO/SwiftF0 en ONNX Runtime Web) + comparación contra la referencia. La separación en navegador es posible (WebGPU) pero frágil y lenta; no es el camino para "priorizar precisión".
- Stack permisivo viable de punta a punta: ffmpeg (LGPL/GPL según build, invocado como proceso) + soundfile/librosa + SwiftF0 (MIT) o torchcrepe/penn (MIT) + pretty_midi/mir_eval (MIT) + onnxruntime (MIT) + pitchy (0BSD). Evitar linkear Essentia, aubio, pedalboard, MELODIA y PESTO (LGPL obliga a permitir re-enlace; en ONNX exportado el estatus del *modelo* entrenado en MIR-1K habría que revisarlo).
- El punto legal más delicado del stack es **qué pesos de separación se usan**; conviene elegir modelos con licencia explícita de uso comercial o entrenar/afinar propios, y documentarlo.
- La dependencia de SwiftF0 "sólo numpy + onnxruntime" lo hace el candidato más simple para compartir exactamente el mismo modelo entre backend (Python) y cliente (onnxruntime-web), evitando discrepancias referencia/alumno por usar trackers distintos.

### Gaps
- No medí ni encontré tiempos de separación concretos en Apple Silicon (MPS) para htdemucs/Roformer en 2026.
- No verifiqué licencias de pesos individuales de `audio-separator` (MDX-Net, BS-Roformer, Mel-Roformer de distintos autores) más allá de la afirmación de un tercero.
- No verifiqué el estado actual de CREPE en TensorFlow.js / `ml5.pitchDetection` en ml5-next-gen, ni de Basic Pitch TS más allá de su inactividad (2023).
- No confirmé soporte WebGPU estable en Safari/iOS a diciembre 2026 (la doc de ORT sólo menciona Technology Preview y puede estar desactualizada).
- Licencia de los datasets de entrenamiento (MIR-1K, MedleyDB CC-BY-NC, MUSDB18) y su efecto sobre pesos derivados: no investigado en fuentes primarias.

---

## 4. Ingeniería de audio que afecta la corrección

### Takeaway
Los errores silenciosos más probables son de **tiempo** (delay/padding de MP3 y priming de AAC que varían según el decodificador: decenas de ms de corrimiento) y de **afinación global** (canciones no afinadas en A=440 o subidas con pitch/velocidad alterados); la compresión con pérdida a bitrates habituales (≥96–128 kbps) degrada poco el f0 y la separación.

### Cited Findings

**Decodificación y offsets temporales**
- MP3 no es exacto a la muestra: tiene delay de codificador, delay de decodificador y relleno final; los decodificadores que ignoran los metadatos de delay/padding dejan esas muestras y el archivo queda más largo — [lista librosa](https://groups.google.com/g/librosa/c/Z1-HXBsHLi0).
- LAME guarda delay y padding en el tag Xing/LAME del primer frame; el decoder de LAME los usa para quitar el relleno inicial — [LAME tag](https://libzplay.sourceforge.net/LAMETAG.html). `lame --decode` salta 1105 muestras al inicio (delay encoder+decoder) en un caso reportado — [FFmpeg trac](https://ffmpeg.org/pipermail/ffmpeg-trac/2023-March/065255.html). (1105 muestras ≈ 25 ms a 44.1 kHz.)
- El modo "gapless" es justamente recortar esas muestras para que el PCM decodificado empiece y termine donde el original — [Audacity-devel](https://sourceforge.net/p/audacity/mailman/message/35523323). FFmpeg agregó en 2016 delay/padding como side data para MP3 — [FFmpeg-devel](https://lists.ffmpeg.org/pipermail/ffmpeg-devel/2016-October/201272.html).
- Los valores declarados pueden ser incorrectos (p.ej. delay 576 en archivos concatenados) o el padding exceder un frame (1152) — [LAME mailing list](https://sourceforge.net/p/lame/mailman/message/27315501/).
- librosa.load intenta SoundFile primero; versiones de soundfile anteriores a 0.11 no soportan MP3 y librosa cae a audioread (que requiere ffmpeg o GStreamer) → el backend efectivo (y su manejo del delay) depende de la instalación — [librosa.load](https://librosa.org/doc/main/generated/librosa.load.html).
- AAC: históricamente se asumía un delay implícito de 2112 muestras; el delay real depende del encoder (iTunes/QuickTime y libfdk_aac 2112; Nero 2336–2808; encoder nativo de FFmpeg 1024) — [Apple QuickTime File Format, Appendix G](https://developer.apple.com/documentation/quicktime-file-format/appendix_g_audio_priming_handling_encoder_delay_in_aac.md); [AAC.js wiki](https://github.com/uupaa/AAC.js/wiki/EncoderDelay). FFmpeg no asume 2112: toma el delay del edit list del MP4 y si no hay asume cero — [FFmpeg-user](https://ffmpeg.org/pipermail/ffmpeg-user/2017-June/036502.html). Hay un ticket donde FFmpeg saltó una cantidad distinta al priming iTunSMPB del archivo — [FFmpeg ticket 10477](https://fftrac-bg.ffmpeg.org/ticket/10477).

**Sample rate, mono/estéreo, nivel, hop**
- CREPE: modelo entrenado a 16 kHz; cualquier entrada se remuestrea — [README CREPE](https://raw.githubusercontent.com/marl/crepe/master/README.md). SwiftF0: mezcla multicanal a mono y remuestrea a 16 kHz (soxr) — [GitHub](https://github.com/lars76/swift-f0). Basic Pitch: mono, 22050 Hz — [GitHub](https://github.com/spotify/basic-pitch). PESTO: acepta varios sample rates sin remuestrear (VQT) — [GitHub](https://github.com/SonyCSLParis/pesto). RVC escribe una copia a 16 kHz con resampler de alta calidad (soxr_vhq) para features/f0 — [preprocess.py](https://huggingface.co/spaces/kiuuiro/applio/raw/main/rvc/train/preprocess/preprocess.py).
- Hop: torchcrepe ejemplifica 5 ms; penn 10 ms; SwiftF0 fija 16 ms; un trabajo que usa el port PyTorch de CREPE reporta que hop de 320 muestras (20 ms a 16 kHz) causó errores en voces femeninas agudas y lo resolvió con hop 80 (5 ms) y submuestreo de la salida — [torchcrepe](https://github.com/maxrmorrison/torchcrepe); [penn](https://github.com/interactiveaudiolab/penn); [swift-f0](https://github.com/lars76/swift-f0); [arXiv:2406.12998](https://arxiv.org/pdf/2406.12998).
- Nivel: SwiftF0 no normaliza; recomienda escalar si el pico es < −35 dBFS — [GitHub](https://github.com/lars76/swift-f0). CREPE no fue entrenado con silencio y a veces asigna alta confianza a regiones silenciosas (por eso `threshold.Silence(-60.)`) — [torchcrepe](https://github.com/maxrmorrison/torchcrepe).
- Rango de f0: SwiftF0 46.875–2093.75 Hz; torchcrepe hasta 2006 Hz (ejemplo voz hablada 50–550); penn ejemplo 30–1000 Hz; restringir `fmin/fmax` cuando se conoce el rango marca fuera de banda como no sonoro — [swift-f0](https://github.com/lars76/swift-f0); [torchcrepe](https://github.com/maxrmorrison/torchcrepe); [penn](https://github.com/interactiveaudiolab/penn).

**Codecs con pérdida**
- Habla, MP3 16–320 kbps (Fuchs & Maxwell, Speech Prosody 2016): errores medios de f0 y de la mayoría de medidas de rango/nivel < 2 % entre 56 y 320 kbps; la asimetría de la distribución de f0 se degrada más (44.8 % de error a 16 kbps) — [Speech Prosody 2016](https://www.doi.org/10.21437/SpeechProsody.2016-107).
- van Son (CoCOSDA 2002): la compresión añade pocos "jump errors" de pitch en vocales; el bitrate no tuvo efecto sobre el error RMS de pitch — [paper](https://www.fon.hum.uva.nl/rob/Publications/CoCOSDA2002paper.pdf).
- Separación: un informe tipo blog (HTDemucs sobre MUSDB18-7s) mide −0.24 dB de SDR medio con entrada MP3 128 kbps vs WAV 24 bit (7.8 vs 8.04 dB) — [StemSplitter research](https://stemsplitter.github.io/research/format-quality/) (fuente no revisada por pares). Un paper de separación informada encuentra mejora de SDR casi igual tras compresión a 256 kbps, con leve degradación a tasas más agresivas — [arXiv:2110.05059](https://arxiv.org/pdf/2110.05059).
- Urbano et al. (ISMIR 2014) estudian robustez de MFCC/chroma a codecs y bitrates (MP3 64–160 kbps) — [ISMIR 2014](https://archives.ismir.net/ismir2014/paper/000326.pdf) (resultados no extraídos).

**Afinación de referencia y transposición**
- `librosa.estimate_tuning(y, sr, resolution=0.01, bins_per_octave=12)`: estima la desviación de afinación de una señal o espectrograma; devuelve `tuning` en [−0.5, 0.5) fracciones de bin (con 12 bins/octava = fracciones de semitono; resolución 0.01 = cents); usa `piptrack` — [librosa 0.11 docs](https://librosa.org/doc/0.11.0/generated/librosa.estimate_tuning.html).
- Octava: USDX normaliza el tono del jugador a la octava de la nota objetivo antes de comparar (ver §6) — [UNote.pas](https://github.com/UltraStar-Deluxe/USDX/blob/master/src/base/UNote.pas); Kumar et al. (2026) usan pitch normalizado por la tónica en log2 e invariante a octava — [arXiv:2602.06917](https://arxiv.org/abs/2602.06917).
- Simply Sing transpone la canción al rango del usuario — [hellosimply.com](https://hellosimply.com/simply-sing); Smule ofrece pitch-shifting de la pista (función VIP) — [Smule Help](https://smule.zendesk.com/hc/en-us/articles/35739735608852-Pitch-Shifting-Backing-Track).

### Inferences
- Regla práctica: **decodificar una sola vez con ffmpeg a WAV/PCM canónico** (p.ej. 44.1 kHz estéreo para separación) y derivar *todo* (stems, f0, reproducción al alumno) de ese mismo PCM. Así cualquier offset de codec es común a referencia y acompañamiento y se cancela; el problema sólo aparece si el cliente reproduce el mp3 original con otro decodificador (Web Audio/AVFoundation) mientras la referencia se calculó con otro → servir al cliente el audio transcodificado propio o medir el offset.
- 25–50 ms de corrimiento importan: son del orden del "collar" de 80 ms usado para evaluar errores (Kumar et al.) y de 2–5 frames de f0.
- Estimar la afinación global (`estimate_tuning` sobre el stem vocal o la mezcla) y guardar la referencia en **cents relativos a la afinación detectada**; si |desvío| es grande (p.ej. > 30–40 cents) sospechar upload acelerado/pitch-shifted y avisar. La cuantización a semitonos debe hacerse *después* de restar ese desvío.
- No hay evidencia de que haga falta rechazar MP3 ≥128 kbps; sí conviene advertir en bitrates muy bajos (<64 kbps), donde tanto f0 como separación se degradan.
- Mono vs estéreo: los separadores modernos esperan estéreo; pasar a mono sólo *después* de separar. Los trucos mid/side (voz al centro) quedan como heurística auxiliar barata (p.ej. para validar que el stem vocal correlaciona con el canal mid), no como método principal.

### Gaps
- No encontré estudios que midan el efecto del **filtro de resampleo** (44.1→16 kHz) sobre la precisión de CREPE/RMVPE/SwiftF0.
- No encontré evaluación publicada de f0 **de canto** vs bitrate MP3/AAC (los estudios son de habla) ni de separación revisada por pares con codecs.
- No verifiqué cómo torchaudio/soundfile (libsndfile+mpg123) tratan hoy el delay de MP3 frente a ffmpeg; hay que medirlo empíricamente (test: WAV → MP3 → decodificar con cada backend → correlación cruzada).
- Loudness normalization (EBU R128) y su efecto en separación/f0: sin fuentes.
- Detección automática de uploads sped-up/nightcore: sin fuentes; sólo la heurística de afinación.

---

## 5. Recetas de post-proceso que hacen "correcto" el f0

### Takeaway
La receta estándar documentada es: **decodificación Viterbi (penaliza saltos de octava) + umbral sobre periodicidad/confianza suavizada con mediana + compuerta de silencio/energía del stem vocal + segmentación en notas por HMM/penalidad de duración + corrección humana**; para robustez adicional, combinar varios estimadores ponderando por confianza (como hace Smule entre intérpretes).

### Cited Findings
- Viterbi vs argmax: el argmax "can cause double/half frequency errors"; Viterbi los reduce penalizando saltos grandes de pitch; es el default de torchcrepe — [torchcrepe](https://github.com/maxrmorrison/torchcrepe). penn ofrece `argmax|pyin|viterbi` y señala que Viterbi es el más usado (pYIN, CREPE) pero lento — [penn](https://github.com/interactiveaudiolab/penn).
- Periodicidad/voicing: `torchcrepe.filter.median(periodicity, 3)` (15 ms a hop 5 ms) + `torchcrepe.threshold.At(.21)`; para habla limpia "a 10-20 millisecond window with a threshold of 0.21 has worked"; `threshold.Hysteresis` para eliminar regiones sonoras espurias (más parámetros); `threshold.Silence(-60.)` porque CREPE da alta confianza en silencio; `filter.mean` para suavizar artefactos de cuantización — [torchcrepe](https://github.com/maxrmorrison/torchcrepe).
- penn: interpolación lineal de tramos no sonoros por debajo de un umbral de periodicidad (`interp_unvoiced_at=.065`) — [penn](https://github.com/interactiveaudiolab/penn).
- SwiftF0: voicing = confianza ≥ 0.5; frames cuyo mejor pitch cae fuera de `[fmin,fmax]` reciben confianza 0; compuerta por `loudness_db` para quitar música de fondo residual; `segment_notes` con penalidad por nota `pitch_hold_ms` (default 80; subir = menos notas, más largas) — [swift-f0](https://github.com/lars76/swift-f0).
- pYIN + Tony: nota = decodificación Viterbi de un HMM sobre el pitch track; Tony es la UI de corrección (selección de candidatos de pitch alternativos, edición de notas) — [proyecto pYIN](https://code.soundsoftware.ac.uk/projects/pyin); [Tony](https://sonicvisualiser.org/tony).
- Agregación/ensemble (Smule): histograma por frame ponderado por confianza de YIN entre muchas tomas → HMM entrenado con pitch tracks MIDI existentes → Viterbi entre notas y silencios → eventos MIDI — [US10460711](https://patents.google.com/patent/US10460711).
- Cuantización musical: UltraSinger cuantiza a la tonalidad detectada para quitar slides y notas fuera de escala (default) — [UltraSinger README](https://raw.githubusercontent.com/rakuri255/UltraSinger/main/README.md). MakeDiffSinger hace lo inverso para datos de entrenamiento: `correct_cents.py` ajusta las notas a lo realmente cantado, y fusiona slurs demasiado cortos — [MakeDiffSinger](https://github.com/openvpi/MakeDiffSinger/blob/main/variance-temp-solution/README.md).
- Consistencia de algoritmo: MakeDiffSinger pide usar "same algorithm and same model" de f0 en la preparación y en el uso posterior — [MakeDiffSinger](https://github.com/openvpi/MakeDiffSinger/blob/main/variance-temp-solution/README.md).
- Human-in-the-loop documentado: SlurCutter (DiffSinger), Tony, Yass, la UI de revisión de karaoke-gen (para letra), la corrección colaborativa de Songle y el modo "draw" de MiruSinger (el usuario dibuja sobre el f0 vocal estimado del CD para mejorar la extracción) — [MakeDiffSinger](https://github.com/openvpi/MakeDiffSinger); [Tony](https://sonicvisualiser.org/tony); [Yass Reloaded](https://doubledee73.github.io/Yass-Reloaded/editor/overview.html); [karaoke-gen](https://github.com/nomadkaraoke/karaoke-gen); [Songle ISMIR 2011](https://archives.ismir.net/ismir2011/paper/000014.pdf); [MiruSinger (Interaction 2007)](https://staff.aist.go.jp/m.goto/PAPER/INTERACTION2007nakano.pdf).
- Problemas de separación que contaminan el f0 (según el survey 2026): acompañamiento clasificado como voz, fuentes vocales superpuestas (coros/dobles) e interferencia residual — [arXiv:2601.12153](https://arxiv.org/abs/2601.12153).
- Vibrato: la supresión de vibrato ayuda a la segmentación y a la detección de pitch (patente asignada a SoundHound, US8468014) — [Google Patents](https://patents.google.com/patent/US8468014).
- Intención vs ejecución: Guillory, Basu & Morris (Microsoft Research, AAAI 2010, "User-Specific Learning for Recognizing a Singer's Intended Pitch") reportan 20–30 % menos errores de clasificación de pitch con entrenamiento específico del cantante frente a una línea base comparable a herramientas comerciales — [MSR](https://www.microsoft.com/en-us/research/?p=318008).

### Inferences
- Receta propuesta para la referencia (offline, precisión > velocidad):
  1. f0 con 2–3 estimadores sobre el stem vocal (p.ej. SwiftF0, RMVPE, torchcrepe-full/penn con Viterbi), mismo hop re-muestreado a una grilla común (10 ms).
  2. Voicing = confianza suavizada (mediana ~15–30 ms, histéresis) **AND** energía del stem vocal sobre un piso relativo (−40/−60 dB) — necesario porque los trackers "siguen" el residuo instrumental cuando la voz calla.
  3. Consenso: aceptar frames donde ≥2 estimadores coinciden dentro de ~50 cents; donde difieren en ~1200 cents (error de octava) resolver con continuidad (Viterbi/mediana local) y con el rango vocal global del tema; marcar el resto como "baja confianza" para revisión.
  4. Rellenar huecos sonoros muy cortos (< 50–80 ms) y descartar islas sonoras muy cortas; mediana corta sobre el f0 (3–5 frames) sin borrar vibrato.
  5. Notas: HMM/penalidad de duración (tipo pYIN-notes / `segment_notes`), restando antes el desvío de afinación global; conservar **ambas** representaciones (contorno f0 continuo y notas).
  6. Cross-check opcional con un modelo polifónico/saliencia sobre la mezcla (Basic Pitch, MELODIA sólo en I+D) para detectar tramos donde el stem perdió la voz o tomó un coro.
  7. UI de corrección con los tramos de baja confianza resaltados.
- No aplicar "quantize to key" a la referencia docente por defecto: borra blue notes, apoyaturas y modulaciones; ofrecerlo como vista simplificada.
- Usar el **mismo tracker** (o al menos el mismo modelo) para referencia y alumno reduce sesgos sistemáticos (lección de MakeDiffSinger).

### Gaps
- No encontré papers/benchmarks públicos que cuantifiquen la ganancia de un **ensemble de trackers** sobre voz separada (la idea está sustentada sólo por la patente de Smule, entre intérpretes).
- Umbrales (0.21, 0.5, −60 dB, 80 ms) provienen de READMEs y de habla limpia; no hay valores validados para voz cantada separada de mezclas comerciales → calibrar con datos propios.
- No investigué el manejo de armonías/dobles de voz (lead vs backing) más allá de mencionarlo como fuente de error; es tema de los separadores (otro investigador).
- Rutinas publicadas de corrección de saltos de octava específicas (más allá de Viterbi): no encontradas.

---

## 6. Literatura de evaluación automática del canto que consume la melodía de referencia

### Takeaway
La evaluación basada en referencia sigue un esquema estable desde 2006–2013: **f0 del alumno vs referencia (MIDI o voz de referencia) → alineación (DTW o sincronía forzada) → desvío de entonación en cents + medida de ritmo (desvío del camino DTW / onsets)**, con correlaciones ~0.8 con jueces humanos; los juegos usan una versión más cruda (acierto por nota con tolerancia en semitonos e invariancia de octava). La investigación 2025–2026 se mueve hacia modelos aprendidos con contexto temporal, tolerancias calibradas por docente y métodos sin referencia.

### Cited Findings

**Revisiones**
- dos Santos & Masiero, "A Survey on 30+ Years of Automatic Singing Assessment and Singing Information Processing", arXiv:2601.12153 (17-ene-2026): los primeros sistemas comparaban contra metadatos (partitura/MIDI); otros contra una voz objetivo extraída de grabaciones comerciales (MiruSinger, Nakano et al. 2007; Narang et al. 2022 con stems separados); f0 es la característica más usada; alineación con DTW (Tsai & Lee 2011; Bozkurt et al. 2017; Yu et al. 2015; Zhang et al. 2021), Viterbi (Lal 2006) o HMM (Bonada et al. 2006; Qiu 2012) — [arXiv](https://arxiv.org/abs/2601.12153).
- Trackers usados en la literatura según el survey: YIN (Cantus, Pérez-Gil et al. 2016; Qiu 2012), CREPE (TuneIn, Rosenzweig et al. 2020), RAPT (Lal 2006), Melodia (Bozkurt et al. 2017), PreFEst (MiruSinger) — [arXiv](https://arxiv.org/abs/2601.12153).
- Métricas citadas: Wilson et al. (2008) precisión en cents; TuneIn muestra desvío de entonación en cents con colores; Cantus puntúa 0–10 con nota máxima para desvíos dentro de 1/3 de semitono; Qiu (2012) tasa de frames erróneos con tolerancia de semitono; Bonada et al. (2006) 95 % de precisión de segmentación con tolerancia de 30 ms — [arXiv](https://arxiv.org/abs/2601.12153).
- Problemas abiertos según el survey: falta de marcos de evaluación estandarizados; separar la voz del alumno de reverberación/acompañamiento/público; artefactos y mala generalización de la separación de la voz objetivo desde pistas comerciales; modelado de expresividad — [arXiv](https://arxiv.org/abs/2601.12153).

**Papers núcleo**
- Molina, Barbancho, Gómez, Barbancho & Tardón, "Fundamental frequency alignment vs. note-based melodic similarity for singing voice assessment", ICASSP 2013, pp. 744–748, DOI 10.1109/ICASSP.2013.6637747: compara (a) alinear curvas f0 con DTW y (b) transcribir a notas y comparar a nivel nota; concluye que el sistema sirve para calificación automática y que las medidas basadas en DTW son especialmente simples y efectivas para entonación y ritmo — [OpenAlex](https://api.openalex.org/works/doi:10.1109%2FICASSP.2013.6637747); [MTG](https://mtg.upf.edu/node/2733). Tesis previa: E. Molina, "Automatic scoring of singing voice based on melodic similarity measures", UPF, 2012 — [PDF](https://emilio-molina.github.io/publications/Molina-2012-Automatic-scoring-of-singing-voice-based-on-melodic-similarity-measures.pdf).
- Tsai & Lee, "Automatic Evaluation of Karaoke Singing Based on Pitch, Volume, and Rhythm Features", IEEE Trans. Audio, Speech, and Language Processing (el survey lo cita como 2011; versión de conferencia "An automated singing evaluation method for karaoke systems", 2011): calificaciones de pitch y volumen por DTW, ritmo comparando la fuerza de onsets con el acompañamiento; **correlación de Pearson 0.82** con evaluaciones humanas — [índice](https://manuscript.isc.ac/Inventory/49/1379238.htm); [NTUT](https://ntut.elsevierpure.com/en/publications/an-automated-singing-evaluation-method-for-karaoke-systems/); [arXiv survey](https://arxiv.org/abs/2601.12153).
- Gupta, Li & Wang, "Perceptual Evaluation of Singing Quality", APSIPA ASC 2017 (PESnQ): adapta la idea de PESQ al canto con características perceptuales comparadas contra una referencia; versión extendida "A technical framework for automatic perceptual evaluation of singing quality", APSIPA Trans. SIP 7, 2018, DOI 10.1017/ATSIP.2018.10 — [PDF 2017](https://smcnus.comp.nus.edu.sg/archive/pdf/2017-2018/2017_Perceptual_Evaluation_of_Singing_Quality.pdf); [journal](https://nowpublishers.com/article/Details/SIP-094).
- Gupta et al., APSIPA 2018 y TASLP 2019 (evaluación **sin referencia**, medidas sobre histograma de pitch): señalan que los sistemas tipo karaoke con referencia están limitados por necesitar un cantante de referencia profesional o las notas de la canción — [APSIPA 2018](https://smcnus.comp.nus.edu.sg/archive/pdf/2017-2018/2018_APSIPA2018_automatic-evaluation-singing.pdf); [TASLP 2019](https://smcnus.comp.nus.edu.sg/archive/pdf/2019-2021/2019_Chitra_TASLP_08871113.pdf).
- Bozkurt, Baysal & Yüret, "A Dataset and Baseline System for Singing Voice Assessment", CMMR 2017: base de series f0 de interpretaciones cantadas (obtenidas con un detector f0 del estado del arte) y sistema base flexible; el survey reporta 1 018 grabaciones de canto y 2 599 de piano, exactitud media 0.74 en validación cruzada, f0 con Melodia y DTW; datos recolectados en un conservatorio con evaluaciones de jurado — [blog de D. Yüret](https://www.denizyuret.com/2017/09/a-dataset-and-baseline-system-for.html); [arXiv survey](https://arxiv.org/abs/2601.12153).
- Nakano, Goto & Hiraga, "MiruSinger: A Singing Skill Visualization Interface Using Real-Time Feedback and Music CD Recordings as Referential Data" (IEEE, 10–12 dic 2007, pp. 75–76): visualiza en tiempo real f0 y vibrato del usuario comparándolos con la trayectoria f0 **estimada de la voz en grabaciones de CD**; modos sing / listen / draw — [listado IEEE](https://search.isc.ac/Inventory/49/3183818.htm); [Interaction 2007 (JP)](https://staff.aist.go.jp/m.goto/PAPER/INTERACTION2007nakano.pdf).
- Kumar, Jaiswal, Singh & Arora, "Automatic Detection and Analysis of Singing Mistakes for Music Pedagogy", arXiv:2602.06917 (6-feb-2026): detección por frame de errores de frecuencia y amplitud del alumno respecto del docente; f0 con Praat-Parselmouth (ventana 60 ms, hop 10 ms), normalizado por la tónica en log2 invariante a octava; sin DTW (grabaciones sincronizadas con calibración de latencia por correlación); en F1 por frame con collar de 80 ms la regla por umbral logra 64–67 y una TCN 82–87; los umbrales óptimos de la regla difieren entre docentes (~12 a ~22 cents); "learning-based methods are superior to rule-based methods" — [arXiv](https://arxiv.org/abs/2602.06917).
- Hsieh et al., Interspeech 2025: evaluación de precisión de afinación **sin voz de referencia**, basada en tonalidad/teoría musical — [ISCA](https://www.isca-archive.org/interspeech_2025/hsieh25c_interspeech.pdf).
- SingMOS-Pro (2025): benchmark con 7 981 clips anotados, incluye "Melody MOS" (naturalidad melódica y precisión de pitch) — [arXiv:2510.01812](https://arxiv.org/pdf/2510.01812).
- Otros números del survey: Lin et al. (2014) 94.81 % de precisión media de entonación tras entrenamiento; Faghih et al. (2022) detección de onsets en tiempo real con demoras de 46–230 ms — [arXiv](https://arxiv.org/abs/2601.12153).

**Cómo puntúan los juegos (código abierto verificable)**
- UltraStar Deluxe (`src/base/UNote.pas`): (1) lleva el tono del jugador a la octava de la nota: `while (CurrentSound.Tone - CurrentLineFragment.Tone > 6) do CurrentSound.Tone := CurrentSound.Tone - 12` (y simétrico < −6); (2) tolerancia `Range := 2 - Ini.Difficulty` semitonos (fácil 2, medio 1, difícil 0); (3) acierto si `Abs(CurrentLineFragment.Tone - CurrentSound.Tone) <= Range`, y las notas de rap siempre cuentan; (4) puntos proporcionales al valor de la nota, con factor por tipo (golden) y bonus por línea — [UNote.pas](https://github.com/UltraStar-Deluxe/USDX/blob/master/src/base/UNote.pas).
- Rock Band (comunidad): el puntaje vocal depende sólo del pitch — [RhythmGamingWorld](https://rhythmgamingworld.com/?p=388732). Karaoke Revolution comparaba la fundamental filtrada con la nota MIDI — [IEEE Spectrum](https://spectrum.ieee.org/the-making-of-the-beatles-rock-band).

**Tiempo real del micrófono**
- PESTO: latencia < 10 ms, ~130k parámetros, streaming — [arXiv:2508.01488](https://arxiv.org/abs/2508.01488). SwiftF0: streaming con 176 ms de lookahead — [GitHub](https://github.com/lars76/swift-f0). CREPE: sus ~22 M de parámetros limitan el despliegue en tiempo real — [arXiv:2508.18440](https://arxiv.org/abs/2508.18440).
- McLeod (pitchy) orientado a tiempo real; YIN "best balance of accuracy and speed" pero con valores incorrectos ocasionales (notas de la librería pitchfinder); pYIN reduce duplicaciones de octava y errores de voicing respecto de YIN — [pitchy](https://www.npmjs.com/package/pitchy); [pitchfinder](https://docsearch.algolia.com/mcp/docs/repo/peterkhayes/pitchfinder); [proyecto pYIN](https://code.soundsoftware.ac.uk/projects/pyin).
- Latencia de dispositivo: Smule alinea temporalmente las capturas para compensar las distintas demoras de audio de cada dispositivo — [US10460711](https://patents.google.com/patent/US10460711); Kumar et al. calibran latencia por correlación — [arXiv:2602.06917](https://arxiv.org/abs/2602.06917).

### Inferences
- Diseño de puntaje recomendado en dos capas: (a) **feedback en vivo** estilo juego (acierto por nota, invariante a octava, tolerancia configurable, p.ej. ±50/±100 cents) con un tracker de baja latencia; (b) **análisis post-toma** con f0 de alta calidad: restar transposición global (mediana de la diferencia en cents, permitiendo octavas), DTW con banda restringida para separar error de ritmo (desvío del camino respecto de la diagonal) del error de entonación (distancia en cents a lo largo del camino), reportado por nota/frase.
- En modo karaoke (alumno canta sobre la pista) el tiempo está anclado: conviene sincronía forzada + calibración de latencia (como Kumar/Smule) y DTW sólo local; el DTW libre "perdona" errores de ritmo.
- Umbrales docentes de 12–22 cents (Kumar) y 33 cents (Cantus) vs 100–200 cents de los juegos: la tolerancia debe ser **parámetro pedagógico**, y la precisión de la referencia tiene que ser claramente mejor que el umbral elegido (una referencia con ±30 cents de ruido invalida un umbral de 20 cents).
- La referencia extraída de un cantante profesional contiene vibrato, portamentos y scoops; evaluar contra el contorno crudo penaliza al alumno por no imitarlos. Evaluar afinación contra **notas** (centro de nota estable) y usar el contorno sólo para feedback visual/expresivo.
- El 0.82 de Tsai & Lee y el 0.74 de Bozkurt marcan el techo realista de acuerdo con jueces usando sólo pitch/ritmo/volumen.

### Gaps
- No pude extraer el texto completo de Molina (2012/2013) ni de PESnQ (2017) (PDF binarios sin `pdftotext`): faltan detalles de implementación (función de costo DTW, tracker, tamaño de dataset, correlaciones exactas, tratamiento de transposición). Los PDFs están enlazados arriba.
- Año/volumen exactos del artículo de Tsai & Lee en IEEE TASLP no confirmados por fuente primaria (el encargo dice 2012; el survey lo cita como 2011).
- "Listening Like a Judge: A Music-Aware Framework for Automatic Singing Performance Evaluation" (arXiv 2606.26451, 2026) apareció en resultados pero no fue leído — [HF papers](https://huggingface.co/papers/2606.26451.md).
- No encontré mediciones publicadas de latencia extremo a extremo (mic → UI) de trackers en navegador/móvil para apps de canto.
- No hallé el código de puntaje de Performous/Vocaluxe/AllKaraoke (sólo USDX verificado).
- Evaluación del alumno cuando canta *sobre* el acompañamiento con parlantes (bleed en el micrófono): el survey lo lista como problema abierto, sin receta.

---

## 7. Consideraciones legales/copyright (breve y factual)

### Takeaway
No hay jurisprudencia clara sobre apps que separan stems o transcriben melodías de canciones subidas por el usuario; el análisis jurídico disponible trata la extracción y reutilización de stems como probable obra derivada sujeta a fair use caso por caso, y los proyectos comunitarios se cubren distribuyendo sólo notas/letra (sin audio) o recomendando material Creative Commons. Esto no es asesoramiento legal.

### Cited Findings
- UltraSinger advierte: "You should only use it on Creative Commons licensed songs." — [README](https://raw.githubusercontent.com/rakuri255/UltraSinger/main/README.md).
- El formato UltraStar separa datos (txt con notas y letra) del audio, que el usuario aporta aparte; el tag `#PROVIDEDBY` existe porque muchos terceros alojan txt de distinta calidad — [usdx.eu/format](https://usdx.eu/format); [Wikipedia: UltraStar](https://en.wikipedia.org/wiki/UltraStar).
- Performous distribuye paquetes de canciones en formato UltraStar que incluyen archivos de licencia con los autores de los materiales y de la conversión (i.e., sólo material con licencia libre) — [performous.org/songs](https://performous.org/songs).
- Análisis legal (Northwestern JTIP, 3-may-2022, "AI Stem Extraction: A Creative Tool or Facilitator of Mass Infringement?"): extraer un stem y usarlo en otro lado "likely qualifies as a 'derivative work'"; sólo el titular puede autorizar obras derivadas; el resultado depende de los factores de fair use (transformación, naturaleza de la obra —las obras musicales están en el núcleo de la protección—, cantidad usada, efecto en el mercado) — [JTIP](https://jtip.law.northwestern.edu/2022/05/03/ai-stem-extraction-a-creative-tool-or-facilitator-of-mass-infringement/).
- Bloomberg Law: una salida puede ser obra derivada no autorizada cuando replica de cerca melodías/estructura de una obra protegida de modo sustancialmente similar — [Bloomberg Law](https://news.bloomberglaw.com/ip-law/ai-generated-music-poses-legal-quandaries-around-transparency).
- Karaoke en general: las fuentes divulgativas señalan falta de jurisprudencia e incertidumbre para el consumidor (referidas a discos CDG, no a apps) — [LegalBeagle](https://legalbeagle.com/6662697-copyright-laws-karaoke.html).
- Práctica de la industria: Smule exige a quien sube una canción aportar una pista de acompañamiento sin voz, y los pitch tracks los agregan sus productores (catálogo licenciado); Moises entrena con "licensed music and tracks created by our own musicians" — [Smule Help](https://smule.zendesk.com/hc/en-us/articles/360001425546-Adding-a-Song-to-the-Songbook); [Apple Developer](https://developer.apple.com/articles/moises/).
- Licencias de software/modelos que restringen uso comercial: ver §3 (Essentia AGPL + modelos CC BY-NC-SA; MELODIA no comercial; pesos de separación) — [Essentia licensing](https://essentia.upf.edu/licensing_information.html); [Zenodo MELODIA](https://zenodo.org/records/1289780); [HF HTDemucs discussion](https://huggingface.co/adefossez/HTDemucs/discussions/1).

### Inferences
- Postura de menor riesgo para el MVP: procesar el archivo **para el mismo usuario que lo subió**, almacenar los derivados (stems, f0, notas) de forma privada por usuario, y **no redistribuir** entre usuarios ni el audio ni la melodía/letra extraída (una melodía transcrita representa la composición, que tiene derechos propios distintos de los del fonograma).
- Un catálogo compartido de melodías extraídas (tipo USDB) cambia el perfil de riesgo y requeriría licencias editoriales o limitarse a dominio público/CC.
- Además del copyright de las canciones, el riesgo "silencioso" es usar pesos/modelos con cláusula no comercial dentro del pipeline.

### Gaps
- No encontré análisis legal específico sobre (a) transcripción de melodía a MIDI como reproducción/obra derivada de la composición, (b) responsabilidad de un servicio con uploads de usuarios para este uso (DMCA safe harbor u homólogos), ni (c) normativa fuera de EE.UU. (UE, Argentina).
- No encontré políticas/takedowns documentados de bases comunitarias de txt UltraStar (USDB).
- No revisé los Términos de Servicio de Moises/Lalal/Yousician sobre contenido subido por usuarios.
