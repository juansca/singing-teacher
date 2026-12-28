# Separación de voz cantada (vocal source separation) como front-end para extraer la melodía

Notas de investigación, estado a diciembre de 2026. Foco: voz vs. acompañamiento en música popular/comercial, como paso previo a pitch/melody extraction en una app de enseñanza de canto.

Convenciones de estas notas:

- **[paper]** = número tomado de la publicación primaria. **[README]** = repositorio/model card oficial. **[leaderboard comunitario]** = MVSEP u otra tabla no revisada por pares. **[snippet]** = dato que vino del resumen del buscador y **no** pude verificar abriendo la fuente primaria; tratar como indicativo.
- Las tres variantes de SDR que aparecen **no son comparables entre sí**:
  - *museval, mediana de medianas* (a veces "cSDR"): "the median SDR across the median SDRs over all 1 second chunks of each test song", calculado con museval — [Mel-RoFormer 2024](https://arxiv.org/html/2409.04702v1). Es la que usan casi todos los papers sobre MUSDB18(-HQ).
  - *SDR global* (SDX'23 / MDX): promedia sobre todas las muestras de tiempo y todas las canciones; el paper aclara que difiere de SiSEC, que usa la mediana — [SDX'23 overview](https://arxiv.org/html/2308.06979v4).
  - *SDR de MVSEP*: por stem, `10·log10(Σs²/Σe²)` sobre la pista entera; el score es la media entre pistas — [Solovyev et al.](https://arxiv.org/html/2305.07489v2).

## 1. Linaje de métodos y SDR vocal reportado en MUSDB18 / MUSDB18-HQ

### Takeaway
Desde 2023 el estado del arte es la familia RoFormer de ByteDance (BS-RoFormer y Mel-Band RoFormer): ~11.5–12.1 dB de SDR vocal entrenando solo con MUSDB18-HQ y 12.7–13.3 dB con datos extra, contra ~9.2–9.4 dB de HT Demucs y ~6.3–6.9 dB de Open-Unmix/Spleeter. Entre 2024 y 2026 el avance fue incremental (SCNet, PolarFormer, SubRoformer, fine-tunes comunitarios) y se mide casi exclusivamente en leaderboards comunitarios (MVSEP), no en papers.

### Cited Findings

**Tabla de linaje (SDR de voces, dB).** Salvo indicación, métrica museval mediana-de-medianas sobre el test de MUSDB18-HQ. "†" = entrenado con datos extra; "‡" = evaluado en MUSDB18 no-HQ.

| Método (año) | SDR voces | Promedio 4 stems | Datos extra | Estado hoy | Fuente |
|---|---|---|---|---|---|
| REPET / RPCA (2011–2013) | no recuperado | — | no usan datos | histórico | [SiSEC 2018](https://arxiv.org/pdf/1804.06267) |
| Wave-U-Net (2018) | 3.96 (orig.) / 4.09 (reproducción) [snippet] | 3.2 | no | histórico | [Demucs README](https://github.com/facebookresearch/demucs); [Cohen-Hadria et al.](https://arxiv.org/pdf/1903.01415) |
| Open-Unmix UMX / UMXHQ (2019) | 6.32 / 6.25 | 5.3 | no | baseline | [open-unmix-pytorch](https://github.com/sigsep/open-unmix-pytorch) |
| Open-Unmix UMXL | 7.21 | — | dataset privado de stems comprimidos | baseline | [open-unmix-pytorch](https://github.com/sigsep/open-unmix-pytorch) |
| Conv-TasNet ‡ | 6.81 | 5.73 | no | histórico | [BS-RoFormer](https://arxiv.org/html/2309.02612) |
| Spleeter †‡ (2019/2020) | 6.86 | 5.91 | 25k canciones (Deezer) | baseline rápido | [BS-RoFormer](https://arxiv.org/html/2309.02612); [Demucs README](https://github.com/facebookresearch/demucs) |
| D3Net † | 7.80 | 6.68 | 1.5k | histórico | [SCNet](https://arxiv.org/html/2401.13276) |
| Demucs v2 | — | 6.3 | no | histórico | [Demucs README](https://github.com/facebookresearch/demucs) |
| ResUNetDecouple+ ‡ | 8.98 | 6.73 | no | histórico | [SCNet](https://arxiv.org/html/2401.13276) |
| KUIELAB-MDX-Net (2021) | 9.00 | 7.5 | no | histórico (base de los MDX de UVR) | [MAJL, Tabla 3](https://arxiv.org/html/2501.03689v1); [Demucs README](https://github.com/facebookresearch/demucs) |
| Hybrid Demucs v3 (2021) | 8.35 | 7.64–7.7 | no | histórico | [SCNet](https://arxiv.org/html/2401.13276) |
| Hybrid Demucs v3 † | 8.75 (SCNet) / 8.13 (BS-RoFormer) / 8.04 (Mel-RoFormer) | 8.34 / 7.68 | 800 | histórico | [SCNet](https://arxiv.org/html/2401.13276); [BS-RoFormer](https://arxiv.org/html/2309.02612); [Mel-RoFormer 2024](https://arxiv.org/html/2409.04702v1) |
| HT Demucs v4 (2022) | 7.93 | 7.52 | no | — | [SCNet](https://arxiv.org/html/2401.13276) |
| HT Demucs v4 f.t. † (`htdemucs_ft`) | 9.20 | 9.00 | 800 | baseline fuerte y muy portado | [SCNet](https://arxiv.org/html/2401.13276); [Demucs README](https://github.com/facebookresearch/demucs) |
| Sparse HT Demucs † | 9.37 | 9.27 | 800 | pesos no publicados | [BS-RoFormer](https://arxiv.org/html/2309.02612) |
| TFC-TDF-UNet v3 † (base de MDX23C) | 9.59 | — | sí | superado | [Mel-RoFormer 2024](https://arxiv.org/html/2409.04702v1) |
| BSRNN (2022) | 10.01 | 8.24 | no | superado | [SCNet](https://arxiv.org/html/2401.13276) |
| BSRNN † | 10.47 | 8.97 | 1750 (solo mezclas) | superado | [SCNet](https://arxiv.org/html/2401.13276) |
| SCNet (2024) | 9.89 | 9.00 | no | vigente (liviano) | [SCNet](https://arxiv.org/html/2401.13276) |
| SCNet-large | 10.86 | 9.69 | no | vigente | [SCNet](https://arxiv.org/html/2401.13276) |
| SCNet-large † | 11.1 | 9.92 | MoisesDB (235) | vigente | [SCNet](https://arxiv.org/html/2401.13276) |
| BS-RoFormer L=6 (2023) | 10.66 | 9.80 | no | SOTA (familia) | [BS-RoFormer](https://arxiv.org/html/2309.02612) |
| BS-RoFormer L=12 † | 12.72 | 11.99 | 450 canciones in-house | SOTA (familia) | [BS-RoFormer](https://arxiv.org/html/2309.02612) |
| BS-RoFormer (reimpl. en paper Mel-RoFormer) | 11.49 / 12.82 † | — | no / MoisesDB + in-house | SOTA (familia) | [Mel-RoFormer 2024](https://arxiv.org/html/2409.04702v1) |
| Mel-RoFormer (2023, ISMIR LBD) | 11.21 (6 capas) / 11.60 (9 capas) [snippet] | — | no | SOTA (familia) | [Mel-Band RoFormer](https://arxiv.org/html/2310.01809v1) |
| Mel-RoFormer (2024) | **12.08** | — | no | **SOTA en paper, solo MUSDB18-HQ** | [Mel-RoFormer 2024](https://arxiv.org/html/2409.04702v1) |
| Mel-RoFormer † (2024) | **13.29** | — | MoisesDB + in-house | **SOTA en paper** | [Mel-RoFormer 2024](https://arxiv.org/html/2409.04702v1) |

**Referencias bibliográficas de la tabla**

- *Open-Unmix – A Reference Implementation for Music Source Separation*, Stöter, Uhlich, Liutkus, Mitsufuji, JOSS 2019, DOI 10.21105/joss.01667 — [open-unmix-pytorch](https://github.com/sigsep/open-unmix-pytorch)
- *Spleeter: a fast and efficient music source separation tool with pre-trained models*, Hennequin, Khlif, Voituret, Moussallam, JOSS 5(50), 2020, DOI 10.21105/joss.02154 — [deezer/spleeter](https://github.com/deezer/spleeter)
- *Music Source Separation with Band-Split RoPE Transformer*, Wei-Tsung Lu, Ju-Chiang Wang, Qiuqiang Kong, Yun-Ning Hung (ByteDance SAMI), arXiv:2309.02612, sept. 2023; 93.4M parámetros (D=384, L=12, 8 heads) — [BS-RoFormer](https://arxiv.org/html/2309.02612)
- *Mel-Band RoFormer for Music Source Separation*, Wang, Lu, Won, Chen, Song (ByteDance), arXiv:2310.01809, ISMIR 2023 Late-Breaking Demo — [arXiv](https://arxiv.org/html/2310.01809v1); [programa ISMIR 2023](https://ismir2023program.ismir.net/lbd_353.html); autores según [audiojs/mel-roformer](https://huggingface.co/audiojs/mel-roformer)
- *Mel-RoFormer for Vocal Separation and Vocal Melody Transcription*, arXiv:2409.04702, 7 sept. 2024 (ByteDance; la página HTML no lista autores ni venue) — [arXiv](https://arxiv.org/html/2409.04702v1)
- *SCNet: Sparse Compression Network for Music Source Separation*, Tong, Zhu, Chen, Kang, Jiang, Li, Wu, Meng, arXiv:2401.13276, ene. 2024 — [SCNet](https://arxiv.org/html/2401.13276)
- *The Sound Demixing Challenge 2023 – Music Demixing Track*, Fabbro, Uhlich, Lai et al. (27 autores), TISMIR 7(1):63–84, 2024 — [arXiv abs](https://arxiv.org/abs/2308.06979)
- *Benchmarks and leaderboards for sound demixing tasks*, Solovyev, Stempkovskiy, Habruseva, arXiv:2305.07489 (v2 mayo 2024) — [arXiv](https://arxiv.org/html/2305.07489v2)
- *The 2018 Signal Separation Evaluation Campaign* (SiSEC 2018), arXiv:1804.06267 — [arXiv](https://arxiv.org/pdf/1804.06267)

**Detalles y matices**

- En SiSEC 2018, RPCA, dos variantes de REPET (REP1, REP2), HPSS y 2DFT se evaluaron como métodos "model-based" implementados en nussl, sin usar los datos de entrenamiento de MUSDB18; el paper dice que estos métodos rinden peor que los de deep learning [snippet] — [SiSEC 2018](https://arxiv.org/pdf/1804.06267)
- La diferencia Mel vs. Band-Split: Mel-RoFormer reemplaza el band-split por una proyección en bandas Mel **solapadas**; los autores reportan +0.43 y +0.58 dB en voces sobre BS-RoFormer para 6 y 9 capas; rinde peor que band-split en bajo [snippet] — [Mel-Band RoFormer](https://arxiv.org/html/2310.01809v1)
- Variantes de Mel-RoFormer a **24 kHz mono** (entrenadas con MUSDB18-HQ + MoisesDB): small 9.1M parámetros → 11.01 dB voces; large 50.7M → 12.69 dB. BS-RoFormer equivalentes: 8.0M → 10.56; 48.4M → 12.19 — [Mel-RoFormer 2024](https://arxiv.org/html/2409.04702v1)
- El paper de BS-RoFormer no reporta un modelo L=12 sin datos extra, así que el salto 10.66 → 12.72 mezcla profundidad y datos — [BS-RoFormer](https://arxiv.org/html/2309.02612)
- **SDX'23, Leaderboard C (cualquier dato), SDR global, set privado MDXDB21:** 1.º SAMI-ByteDance (BS-RoFormer) voces 11.36 / media 9.97; 2.º ZFTurbo (ensemble de UVR-MDX-Net + variantes de HTDemucs) 10.51 / 9.26; 3.º kimberley_jensen 10.40 / 9.18; 4.º kuielab 10.01 / 8.97; baseline BSRNN 7.98 / 6.14 — [BS-RoFormer](https://arxiv.org/html/2309.02612); [SDX'23 overview](https://arxiv.org/html/2308.06979v4)
- SDX'23 mejoró ~1.64 dB sobre el ganador de MDX'21 (Audioshake, 8.33 dB) — [SDX'23 overview](https://arxiv.org/html/2308.06979v4)
- **Leaderboards "robustos" de SDX'23** (entrenar con datos corruptos): A/LabelNoise ganó CCOM con HTDemucs + loss truncation (voces 8.37, media 7.46); B/Bleeding ganó kuielab con TFC-TDF-UNet v3 (voces 7.74, media 6.58) — [SDX'23 overview](https://arxiv.org/html/2308.06979v4)
- **SDR no predice preferencia perceptual:** en el listening test de SDX'23 (7 evaluadores, 583 comparaciones) TrueSkill ordenó kimberley_jensen 1.º, ZFTurbo 2.º, SAMI-ByteDance 3.º (inverso al SDR) y el paper dice que "the figure does not show a clear correlation between objective scores and the judgements made by the listeners"; el premio se repartió en partes iguales — [SDX'23 overview](https://arxiv.org/html/2308.06979v4)
- Un estudio de escucha de 2025 también señala que SDR no siempre se alinea con la percepción y usa HTDemucs-ft y SCNet-large como baselines actuales [snippet] — [arXiv 2507.06917](https://web3.arxiv.org/pdf/2507.06917)
- **Apollo no es un separador:** *Apollo: Band-sequence Modeling for High-Quality Audio Restoration*, Kai Li, Yi Luo, ICASSP 2025, es un modelo generativo de restauración de audio degradado por códecs, evaluado en MUSDB18-HQ y MoisesDB — [arXiv 2409.08514](https://arxiv.org/abs/2409.08514)

**2024–2026: números de leaderboards comunitarios (MVSEP), no de papers**

- Los datasets de MVSEP: *Multisong* = 100 pistas de 1 minuto a 44.1 kHz de muchos géneros; *Synth* = 100 pistas de 1 minuto armadas mezclando al azar voces e instrumentales; los stems de referencia no son públicos (test ciego). Los autores admiten "a small chance" de que algunas pistas hayan estado en el entrenamiento de algún modelo — [Solovyev et al.](https://arxiv.org/html/2305.07489v2)
- Multisong, SDR voces, 2023 [paper de MVSEP]: Spleeter 2-stems 5.81; Unmix XL 6.66; htdemucs 8.18; htdemucs_ft 8.42; Kim_Vocal_1 9.36; MDX23 (ZFTurbo) 9.56 — [Solovyev et al.](https://arxiv.org/html/2305.07489v2)
- Multisong, SDR voces / instrumental, página de algoritmos de MVSEP consultada dic. 2026 **[leaderboard comunitario]** — [mvsep.com/algorithms](https://mvsep.com/algorithms):
  - Demucs4 Vocals 2023 (fine-tune): 9.04 / 15.35
  - UVR-MDX-NET-Voc_FT (MDX-B): 9.64 / 15.95
  - MDX23C 8K FFT Full Band v2: 10.36 / 16.66
  - SCNet 10.25 / 16.56; SCNet Large 10.74 / 17.05; SCNet XL 10.96 / 17.27; SCNet XL IHF 11.11 / 17.41
  - MelBand Roformer: Kimberley Jensen 11.01; ver. 2024.10 11.28; becruily deux 11.35
  - BS Roformer ver. 2025.07: 11.89 / 18.20
  - BS PolarFormer (según MVSEP, arXiv 2509.10534): 62 bandas 11.75 / 18.06; 124 bandas 12.02 / 18.33
  - Sub Roformer (según MVSEP, basado en "SubRoformer: Subband Time-Domain Representation for Music Source Separation", arXiv 2611.08130): 12.23 / 18.54
  - **BS Roformer 124 bands (ver. 2026.07): 12.33 / 18.64** — el más alto de la página
  - Ensemble 2025.06 (BS Roformer ×2 + MelBand Roformer ft + SCNet XL IHF): 11.93 / 18.23
- Leaderboard *Synth* de MVSEP, top por SDR voces **[leaderboard comunitario]**: BS Roformer (2025.07.20, MVSep) 14.58; MVSep Ensemble (2025.06.28) 14.47; BS Roformer (2025.07.15) 14.30; BS PolarFormer Vocals (2026.05) 14.03; mel_band_roformer_ep_125 13.95; BS Roformer finetuned (2024.08.07) 13.57. Los rankings se recalculan cada 3 horas — [MVSEP leaderboard](https://mvsep.com/quality_checker/leaderboard.php)
- Modelos entrenados **solo con MUSDB18HQ** en el repo de ZFTurbo (test MUSDB / Multisong, voces): SC-Former Small 10.46 / 8.83; BS Roformer 11.08 / 9.19; SCNet XL IHF 11.42 / 9.68 **[README comunitario]** — [MSST pretrained_models.md](https://github.com/ZFTurbo/Music-Source-Separation-Training/blob/main/docs/pretrained_models.md)

### Inferences
- El orden relativo es estable entre métricas y datasets: Spleeter/Open-Unmix (~6–7) < Demucs v3/v4 (~8–9.4) < BSRNN/MDX23C/SCNet (~10–11) < RoFormers (~11.5–13.3). Para un proyecto nuevo en 2026, cualquier cosa anterior a HT Demucs es solo referencia histórica.
- El mismo modelo pierde ~2 dB al pasar de MUSDB18-HQ a Multisong (p. ej. SCNet XL IHF 11.42 → 9.68; BS Roformer 11.08 → 9.19): los números de MUSDB18 sobreestiman el rendimiento sobre música comercial variada, que es el caso de uso de la app.
- Desde 2024 la mejora anual en Multisong es de décimas de dB (11.01 Kim 2024 → 12.33 en 2026.07) y proviene de más datos/fine-tuning y variantes de la misma arquitectura band-split + Transformer, no de un paradigma nuevo.
- Las tres cifras distintas para "Hybrid Demucs con datos extra" (8.75 / 8.13 / 8.04) muestran que las tablas comparativas de los papers copian números con condiciones distintas; conviene citar siempre la tabla de origen.
- Dado que SDR no correlaciona con preferencia perceptual en el tramo alto, y que el objetivo acá es fidelidad del contorno de pitch, el SDR sirve para descartar modelos viejos pero no para elegir entre los RoFormers de punta.

### Gaps
- No recuperé los SDR vocales numéricos de REPET y RPCA en MUSDB18: SiSEC 2018 los muestra en una figura (mediana por pista), no en una tabla accesible desde el buscador.
- Los papers de BS PolarFormer (arXiv 2509.10534) y SubRoformer (arXiv 2611.08130) los conozco solo por la cita de MVSEP; no abrí los papers ni verifiqué autores, venue ni SDR en MUSDB18-HQ.
- No encontré un paper revisado por pares de 2025–2026 que supere los 13.29 dB de Mel-RoFormer en MUSDB18-HQ con la métrica museval; puede existir y no haber aparecido en las búsquedas.
- El leaderboard de Papers With Code para MUSDB18 no fue consultado.
- Spleeter: el README de Demucs dice 25k canciones de entrenamiento y la tabla de SCNet dice "2500"; no verifiqué cuál es correcta en el paper de Spleeter (probable errata en SCNet).

## 2. Modelos preentrenados descargables hoy y sus licencias (código, pesos, datos)

### Takeaway
El código de casi todas las herramientas es MIT, pero la licencia de los **pesos** es sistemáticamente ambigua: los checkpoints comunitarios (viperx, Kim, unwa, becruily, etc.) no traen licencia por archivo, la etiqueta "MIT" la afirman UVR y los mirrors, y los datos de entrenamiento son desconocidos o incluyen MUSDB18 (solo uso académico). La vía más simple para usar los mejores modelos es `python-audio-separator` (MIT, descarga automática, MPS/CoreML/CUDA); Demucs sigue funcionando pero el repo oficial está archivado.

### Cited Findings

**Demucs (Meta / Alexandre Défossez)**
- El repo `facebookresearch/demucs` está archivado ("archived by the owner on Jan 1, 2025. It is now read-only"); el README dice que el autor ya no trabaja en Meta y que "this repository is not maintained anymore"; el fork es `adefossez/demucs`, donde solo se procesan bug fixes importantes — [facebookresearch/demucs](https://github.com/facebookresearch/demucs)
- Licencia del código: MIT — [facebookresearch/demucs](https://github.com/facebookresearch/demucs)
- Modelos: `htdemucs` (default, MusDB + 800 canciones), `htdemucs_ft` (fine-tuned, ~4× más lento), `htdemucs_6s` (agrega piano y guitarra), `hdemucs_mmi` (v3 reentrenado), `mdx` (solo MusDB HQ), `mdx_extra` (datos extra **incluyendo el test set de MusDB**), `mdx_q` / `mdx_extra_q` (cuantizados) — [facebookresearch/demucs](https://github.com/facebookresearch/demucs)
- Datos de entrenamiento: "MUSDB HQ dataset + an extra training dataset of 800 songs", sin más detalle — [facebookresearch/demucs](https://github.com/facebookresearch/demucs)
- A octubre de 2026 existe un paquete `demucs 4.1.0` (usado como referencia en benchmarks de terceros con PyTorch 2.14.1) — [demucs-mlx en PyPI](https://pypi.org/project/demucs-mlx/)

**Spleeter (Deezer)**
- Código MIT; la página no declara licencia para los pesos; modelos de 2, 4 y 5 stems; advierte que para material con copyright hay que "make sure you get proper authorization from right owners beforehand" — [deezer/spleeter](https://github.com/deezer/spleeter)

**Open-Unmix (sigsep / Inria / Sony)**
- Código MIT. Pesos `umxl`: **CC BY-NC-SA 4.0 (no comercial)**, entrenado con un dataset privado de stems comprimidos. `umxhq` (MUSDB18-HQ) y `umx` (MUSDB18 comprimido, banda limitada a 16 kHz): sin licencia declarada en la página — [open-unmix-pytorch](https://github.com/sigsep/open-unmix-pytorch)

**python-audio-separator (nomadkaraoke)**
- Código MIT. Arquitecturas: MDX-Net (`.onnx`), VR Arch (`.pth`), Demucs (`.yaml`), MDXC / RoFormer (`.ckpt` + `.yaml`). No declara licencia separada para los pesos; pide "honor the MIT license by providing credit to UVR and its developers" — [python-audio-separator](https://github.com/nomadkaraoke/python-audio-separator)
- Los modelos se bajan primero del release propio del proyecto y, como fallback, del repo de modelos de UVR o del CDN de Meta (Demucs); cada archivo se valida contra un SHA-256 en `model-checksums.json` — [python-audio-separator](https://github.com/nomadkaraoke/python-audio-separator)
- Aceleración: CUDA 11.8/12.2; Apple Silicon con PyTorch ≥ 2.13 y macOS ≥ 14 (modelos PyTorch por MPS, ONNX por CoreML); DirectML experimental (RoFormer cae a CPU; Demucs no soportado) — [python-audio-separator](https://github.com/nomadkaraoke/python-audio-separator)
- Modelos vocales destacados con el SDR que lista la herramienta (dataset no indicado): `model_bs_roformer_ep_317_sdr_12.9755.ckpt` voces 12.9 / instrumental 17.0; `model_bs_roformer_ep_368_sdr_12.9628.ckpt` 12.9; `vocals_mel_band_roformer.ckpt` 12.6; `melband_roformer_big_beta4.ckpt` 12.5; `mel_band_roformer_kim_ft_unwa.ckpt` 12.4; `htdemucs_ft.yaml` voces 10.8 — [python-audio-separator](https://github.com/nomadkaraoke/python-audio-separator)
- Presets de ensemble: `vocal_balanced` (avg_fft), `vocal_clean` (min_fft), `vocal_full` (max_fft), `vocal_rvc`, y un preset karaoke de 3 modelos (avg_wave). La versión más alta mencionada es 0.47.0 — [python-audio-separator](https://github.com/nomadkaraoke/python-audio-separator)
- Inconsistencia en el README: la ayuda del CLI da como default `model_bs_roformer_ep_317_sdr_12.9755`, pero el ejemplo de Python dice `model_mel_band_roformer_ep_3005_sdr_11.4360.ckpt` — [python-audio-separator](https://github.com/nomadkaraoke/python-audio-separator)

**Ultimate Vocal Remover (UVR, Anjok07 & aufr33)**
- Código MIT, pero el README aclara que la licencia MIT **no cubre** las librerías, redes ni modelos de terceros que UVR empaqueta; cada uno conserva su licencia (listadas en `THIRD_PARTY_NOTICES.md`). Sobre los modelos del Download Center: "check each model's license before using it in your own work, and credit its authors" — [UVR README](https://raw.githubusercontent.com/Anjok07/ultimatevocalremovergui/master/README.md)
- Arquitecturas soportadas (UVR6): BS-Roformer, Mel-Band Roformer, SpatialFormer, DeFormer, SCNet, Bandit, Apollo, MDX-Net, VR, Demucs; la lista de redes también incluye Bandit v2, DBS-BSRNN, SubRoformer, MedleyVox, AudioSR, UniverSR. Autores de modelos acreditados: ZFTurbo, viperx, unwa, Gabox, jarredou, JusperLee — [UVR README](https://raw.githubusercontent.com/Anjok07/ultimatevocalremovergui/master/README.md)
- Requisitos: macOS Apple Silicon (M1+) con Ventura 13.4+; Intel con Monterey 12+; la app no está firmada por Apple. Windows 10/11 con instaladores separados para NVIDIA, RTX 50, AMD y DirectML. Linux "coming after the Mac version". UVR v5.6 sigue disponible — [UVR README](https://raw.githubusercontent.com/Anjok07/ultimatevocalremovergui/master/README.md)

**ZFTurbo / Music-Source-Separation-Training (MSST)**
- Lista de pesos vocales con SDR en Multisong: MDX23C 10.17; HTDemucs4 (MVSep finetuned) 8.78; BS Roformer (viperx) 10.87; MelBand Roformer (viperx) 9.67; MelBand Roformer (KimberleyJensen) 10.98; BS PolarFormer 11.00; DR-RoFormer M v0.1 (orenegaillard) 9.54. El documento **no contiene información de licencia** para ningún modelo — [MSST pretrained_models.md](https://github.com/ZFTurbo/Music-Source-Separation-Training/blob/main/docs/pretrained_models.md)

**Checkpoints comunitarios RoFormer (viperx, Kim, etc.)**
- `model_bs_roformer_ep_317_sdr_12.9755.ckpt` (viperx): un mirror de Hugging Face lo describe como "MIT-asserted by the UVR project; no per-file license upstream" — [rtikw/localmusic-assets](https://huggingface.co/rtikw/localmusic-assets)
- Otro empaquetado del checkpoint de viperx (tomado del repo de ZFTurbo) declara "License: mit" a nivel repo, sin distinguir código de pesos ni mencionar datos de entrenamiento; soporta CUDA → MPS → CPU — [puar-playground/bs-roformer](https://huggingface.co/puar-playground/bs-roformer)
- Un tercer mirror (safetensors) dice "MIT — same as all upstream model releases", afirmación del propio mirror sin enlace a textos de licencia upstream; lista BS-RoFormer viperx (SDR 12.97), MelBand KJ (10.98), MelBand viperx (11.43), MelBand dereverb de anvuew (19.17) y MelBand denoise de aufr33 (27.99) — [AEmotionStudio/roformer-models](https://huggingface.co/AEmotionStudio/roformer-models/blob/main/README.md)
- Mel-Band RoFormer "Kim Vocal" (`KimberleyJSN/melbandroformer`, ~228M parámetros): los ports ONNX y Core AI se publican como MIT; el port ONNX advierte que **los datos de entrenamiento son desconocidos** — [audiojs/mel-roformer](https://huggingface.co/audiojs/mel-roformer); [MelBandRoformer-Vocal-CoreAI](https://huggingface.co/mlboydaisuke/MelBandRoformer-Vocal-CoreAI)

**Restricciones de datos de entrenamiento**
- MUSDB18 / MUSDB18-HQ: el acceso en Zenodo requiere solicitud "since the tracks can only be used for academic purposes"; las pistas de MedleyDB son CC BY-NC-SA 4.0 y las de The Easton Ellises CC BY-NC-SA 3.0; para DSD100 remite al recurso original — [sigsep MUSDB18](https://sigsep.github.io/datasets/musdb.html)
- BS-RoFormer y Mel-RoFormer oficiales de ByteDance se entrenaron con datos in-house (500 canciones en el paper de BS-RoFormer) — [BS-RoFormer](https://arxiv.org/html/2309.02612); [Mel-RoFormer 2024](https://arxiv.org/html/2409.04702v1)

**Ports (ONNX / CoreML / MLX / C++ / navegador)**
- `demucs-mlx` 1.6.1 (5 oct. 2026), MIT: port nativo de Demucs a MLX para Apple Silicon, sin PyTorch en inferencia; soporta htdemucs, htdemucs_ft, htdemucs_6s, hdemucs_mmi, mdx, mdx_extra y cuantizados; paridad de 72–83 dB SNR por stem contra PyTorch, verificada en CI — [demucs-mlx](https://pypi.org/project/demucs-mlx/)
- `mlx-audio-separator` 0.1.20, MIT: port MLX de la inferencia de audio-separator (Roformer, MDXC, MDX, VR, Demucs), macOS 13+ en M1–M4; 163/163 modelos del catálogo pasan su benchmark gate; paridad con audio-separator en 4/4 modelos (rel L2 ≤ 5e-2) — [mlx-audio-separator](https://pypi.org/project/mlx-audio-separator/)
- `demucs.cpp` (sevagh), MIT: C++17 con Eigen y pesos en formato ggml; soporta hdemucs_mmi, htdemucs, htdemucs_6s, htdemucs_ft; "designed for low-memory environments by sacrificing the speed of the Torch implementation"; calidad "practically identical to PyTorch"; incluye un directorio `src_wasm` — [sevagh/demucs.cpp](https://github.com/sevagh/demucs.cpp)
- `free-music-demixer` (sevagh): sitio que corre Demucs v4 del lado del cliente con demucs.cpp compilado a WebAssembly con Emscripten (CPU, no WebGPU) [snippet] — [free-music-demixer](https://www.github.com/sevagh/free-music-demixer)
- `demucs-rs`: port en Rust que compila a WebAssembly y usa WebGPU; su mantenedor advierte que el build WASM es significativamente más lento que el CLI nativo [snippet] — [nikhilunni/demucs-rs](https://github.com/nikhilunni/demucs-rs)
- `demucs-web`: exportación ONNX sobre ONNX Runtime Web con WebGPU/WASM [snippet] — [timcsy/demucs-web](https://github.com/timcsy/demucs-web)
- `audiojs/mel-roformer`, MIT: export ONNX float16 (464 MB) del checkpoint de Kim para onnxruntime-web/WebGPU, más un motor WebGPU propio (`roformer.js`) — [audiojs/mel-roformer](https://huggingface.co/audiojs/mel-roformer)
- `MelBandRoformer-Vocal-CoreAI`, MIT: port comunitario del mismo checkpoint al formato Core AI de Apple (bundle fp16 de ~470 MB), con build AOT para iPhone (A19) y Mac — [MelBandRoformer-Vocal-CoreAI](https://huggingface.co/mlboydaisuke/MelBandRoformer-Vocal-CoreAI)
- Existen además builds ONNX/WebGPU de htdemucs y htdemucs_ft en Hugging Face (no inspeccionados) — [monteslu/htdemucs-ft-webgpu](https://huggingface.co/monteslu/htdemucs-ft-webgpu)

### Inferences
- Para uso **comercial**, ningún modelo de punta tiene una cadena de licencias limpia: (a) los pesos comunitarios no tienen licencia por archivo y su "MIT" es una afirmación de UVR/mirrors; (b) casi todos se entrenaron o afinaron con MUSDB18 (solo académico, con pistas CC BY-NC-SA) y/o con datos no declarados; (c) `mdx_extra` de Demucs incluye el test set de MusDB. El riesgo es de licencia de datos, no de código.
- Los casos con restricción **explícita** son `umxl` (CC BY-NC-SA 4.0). Los casos con permiso más defendible son los pesos de Demucs (publicados por Meta junto a código MIT, aunque sin licencia separada de pesos) y Spleeter (ídem Deezer).
- Si el producto necesita certeza legal, las opciones son: entrenar/afinar un modelo propio con el código de MSST o lucidrains/BS-RoFormer sobre datos con licencia, o contratar un servicio comercial; esto debería decidirse antes de acoplar el pipeline a un checkpoint comunitario.
- Operativamente, `python-audio-separator` es el punto de entrada de menor esfuerzo: un solo paquete MIT cubre Demucs, MDX, VR y RoFormers, con checksums y aceleración en Mac.
- Los modelos más altos del ranking de MVSEP (BS Roformer 2025.07 / 124 bands 2026.07) parecen ser pesos propios del servicio MVSEP; no encontré evidencia de que sean descargables.

### Gaps
- No verifiqué licencias archivo por archivo en los repos originales de viperx, KimberleyJSN, unwa, becruily, gabox, anvuew ni aufr33; tampoco abrí `THIRD_PARTY_NOTICES.md` de UVR.
- Un resultado de búsqueda indicaba que algún proyecto etiqueta los pesos de BS-RoFormer-SW y Mel-Band RoFormer como CC-BY-NC-SA-4.0 y que otro no encontró "explicit license grant" para los pesos de HTDemucs; no pude identificar ni verificar la fuente primaria de esas dos afirmaciones.
- No investigué ports a OpenVINO.
- No confirmé la fecha del último release de Spleeter ni su estado de mantenimiento (la sección Releases venía vacía en la captura), ni qué datos usó Deezer más allá de la cifra "25k songs" citada por Demucs.
- No abrí el repo `lucidrains/BS-RoFormer` (licencia y estado) ni confirmé si ByteDance publicó pesos oficiales (todo indica que no: los pesos abiertos son reentrenamientos comunitarios).

## 3. Costo computacional: CPU vs. GPU vs. Apple Silicon, memoria, tamaño; qué es viable en laptop, servidor, navegador y teléfono

### Takeaway
En Apple Silicon la separación ya no es el cuello de botella: `htdemucs` corre a 42× tiempo real con PyTorch/MPS y 114× con MLX en un M4 Max, y un Mel-Band RoFormer de ~228M parámetros corre a ~6.5× tiempo real en la GPU de un iPhone 17 Pro. En navegador (WebGPU) un RoFormer queda apenas por encima del tiempo real en hardware de gama alta y exige bajar ~460 MB de pesos; en CPU pura los RoFormers son más lentos que el tiempo real, mientras que Demucs ronda 1.5× la duración de la pista según su README.

### Cited Findings

**Demucs**
- CPU: "processing time should be roughly equal to 1.5 times the duration of the track" — [facebookresearch/demucs](https://github.com/facebookresearch/demucs)
- GPU: mínimo 3 GB de VRAM (con `--segment 8`), ~7 GB con argumentos por defecto; los modelos HT soportan segmentos de hasta 7.8 s; `--shifts` multiplica el tiempo y no se recomienda sin GPU; `htdemucs_ft` tarda ~4× más que `htdemucs` — [facebookresearch/demucs](https://github.com/facebookresearch/demucs)
- Benchmark de `htdemucs` sobre 120 s estéreo 44.1 kHz en Apple M4 Max (GPU de 40 núcleos, 128 GB), medianas de 4 llamadas en caliente, sin contar carga de modelo ni decodificación — [demucs-mlx](https://pypi.org/project/demucs-mlx/):

| Backend | Tiempo | Factor tiempo real |
|---|---|---|
| demucs 4.1.0, PyTorch 2.14.1, CPU | 19.4 s | 6× |
| demucs 4.1.0, PyTorch MPS | 2.82 s | 42× |
| Demucs parcheado (STFT/iSTFT en MPS) | 2.39 s | 50× |
| demucs-mlx 1.6.1 (MLX + Metal) | 1.05 s | 114× |

- Descarga de pesos de htdemucs ≈ 160 MB — [demucs-mlx](https://pypi.org/project/demucs-mlx/)
- En un Apple M4 (MPS), clips de 7 s de MUSDB18-7s, tiempos de corrida única: htdemucs 1.8 s/clip; htdemucs_ft 6.4 s; hdemucs_mmi 3.3 s; htdemucs_6s 1.6 s. En esa misma prueba el SDR de voces fue 8.86 (htdemucs), 8.80 (htdemucs_ft), 8.78 (hdemucs_mmi), 8.53 (htdemucs_6s) — benchmark informal de un sitio comercial, no revisado por pares — [stemsplitter model-comparison](https://stemsplitter.github.io/research/model-comparison/)
- Un port MLX anterior reportó ~34× tiempo real en M4 Max (pista de 7 minutos en ~12 s) [snippet] — [Medium, port de Demucs a MLX](https://medium.com/@andradeolivier/i-ported-demucs-to-apple-silicon-it-separates-a-7-minute-song-in-12-seconds-6c4e5cffb5c3)

**RoFormers**
- Tamaños: BS-RoFormer oficial 93.4M parámetros; Mel-RoFormer oficial 105M; variantes 24 kHz mono de 9.1M (small) y 50.7M (large) — [Mel-RoFormer 2024](https://arxiv.org/html/2409.04702v1)
- El checkpoint comunitario de Kim tiene ~228M parámetros; float32 = 927.5 MB, float16 = 464.1 MB — [MelBandRoformer-Vocal-CoreAI](https://huggingface.co/mlboydaisuke/MelBandRoformer-Vocal-CoreAI); [audiojs/mel-roformer](https://huggingface.co/audiojs/mel-roformer)
- MLX vs. python-audio-separator en un M4 mini (12 canciones de MUSDB18-HQ): BS-RoFormer ep_317 2.16× más rápido; MelBand instrumental (gabox) 2.50×; htdemucs_ft 1.40×; UVR-MDX-NET-Inst_HQ_3 1.53×. Solo speedups relativos, sin tiempos absolutos — [mlx-audio-separator](https://pypi.org/project/mlx-audio-separator/)
- En python-audio-separator ≥ 0.47.0 el solapamiento de RoFormer se toma del YAML (`num_overlap`); los modelos con `num_overlap` 4 u 8 hacen 4–6× más forward passes que en 0.46.x; `--mdxc_overlap=2` cambia calidad en las costuras por velocidad. `torch.compile` con autocast acelera inferencias repetidas en MPS y CUDA — [python-audio-separator](https://github.com/nomadkaraoke/python-audio-separator)
- Entrenamiento (para dimensionar un fine-tune propio): BS-RoFormer SDX'23, 4 semanas por stem en 16× A100-80GB; Mel-RoFormer (b), 16× A100-80GB, ~93 días; las variantes 24 kHz, 16× V100-32GB, ~31 días — [BS-RoFormer](https://arxiv.org/html/2309.02612); [Mel-RoFormer 2024](https://arxiv.org/html/2409.04702v1)

**Navegador**
- Mel-Band RoFormer (Kim) en ONNX fp16, segmentos de 8 s tomados cada 4 s, en Apple M4 Max: onnxruntime-web WebGPU 3.0 s por segmento (2.4 s el grafo float32); motor WebGPU propio en Chromium/Metal 1.5–1.7 s; onnxruntime CPU 9 s por segmento — [audiojs/mel-roformer](https://huggingface.co/audiojs/mel-roformer)
- La exportación ONNX no degrada la calidad: mediana de SDR de voces 12.08 dB sobre 50 previews del test de MUSDB18, idéntica en float32 y float16 (SCNet-large en la misma prueba: 11.00) — [audiojs/mel-roformer](https://huggingface.co/audiojs/mel-roformer)
- Una tabla de terceros lista 3–5 min por canción para un separador ONNX en navegador vs. ~30 s en CLI con GPU local; hardware y configuración no claros [snippet] — [dev.to](https://dev.to/aralroca/i-ran-a-neural-network-in-a-browser-tab-to-split-a-song-into-stems-10mk)

**Teléfono**
- iPhone 17 Pro (GPU), Mel-Band RoFormer Kim en Core AI fp16: chunk de 8 s en 1.23 s en caliente (~6.5× tiempo real, carga de modelo 0.57 s); primera corrida en frío 3.82 s (~2.1× tiempo real). Paridad con la salida de Mac: coseno 1.000000 — [MelBandRoformer-Vocal-CoreAI](https://huggingface.co/mlboydaisuke/MelBandRoformer-Vocal-CoreAI)

**Modelos livianos**
- SCNet: 10.08M parámetros (SCNet-large 41.2M); "CPU inference time is only 48% of HT Demucs" (0.669 s vs. 1.38 s en su Tabla 1) — [SCNet](https://arxiv.org/html/2401.13276)
- Spleeter: separa 4 stems "100x faster than real-time when run on a GPU" — [deezer/spleeter](https://github.com/deezer/spleeter)

### Inferences
- Cálculo propio a partir de los datos de audiojs (segmento de 8 s cada 4 s ⇒ cada segundo de audio cuesta tiempo_por_segmento/4): onnxruntime-web WebGPU ≈ 0.75 s de cómputo por segundo de audio (~1.3× tiempo real, una canción de 4 min ≈ 3 min); motor propio ≈ 0.4 (~2.5× tiempo real, ≈ 1.5 min); CPU ≈ 2.25 (más lento que tiempo real, ≈ 9 min). Todo en un M4 Max; en una laptop media será peor.
- Cálculo propio a partir de stemsplitter (M4 base, MPS): htdemucs ≈ 0.26 s por segundo de audio y htdemucs_ft ≈ 0.91, mucho peor que los 42× del M4 Max; la diferencia se explica por overhead fijo en clips de 7 s y corridas en frío, así que el número de demucs-mlx es más representativo de una canción entera.
- Viabilidad por plataforma:
  - *Laptop Apple Silicon*: cualquier modelo es viable offline; htdemucs en segundos, RoFormer grande en decenas de segundos por canción.
  - *Job de servidor*: sin restricción práctica; con GPU, un RoFormer o un ensemble pequeño por canción es barato. En servidor solo-CPU conviene Demucs o SCNet.
  - *Navegador*: viable con WebGPU en hardware reciente, pero la descarga inicial de ~160 MB (htdemucs) a ~460 MB (RoFormer fp16) y la variabilidad de GPU lo hacen frágil como única vía.
  - *Teléfono*: demostrado en un iPhone tope de gama de 2025 con un port comunitario; no hay evidencia para gama media ni Android.
- Como la separación se hace una vez por canción (no en tiempo real mientras el alumno canta), el costo es amortizable: separar en servidor y cachear el stem vocal y/o el contorno de pitch es la arquitectura de menor riesgo.
- Para pitch tracking no hace falta el modelo más pesado: el Mel-RoFormer small de 9.1M parámetros a 24 kHz mono (11.01 dB) ya supera a htdemucs_ft (9.20 dB) con una fracción del cómputo, aunque esos pesos no están publicados.

### Gaps
- No encontré benchmarks absolutos (segundos por canción) de BS-RoFormer / Mel-RoFormer en M1/M2/M3, ni en CPU x86, ni en GPUs NVIDIA de consumo; solo speedups relativos y datos de M4.
- No hay cifras de memoria RAM/VRAM pico para RoFormers en ninguna de las fuentes consultadas.
- No encontré datos para Android ni para iPhones anteriores al 17 Pro.
- El documento PERFORMANCE de demucs.cpp (tiempos y memoria en CPU/WASM) no fue consultado.
- Todos los números de Apple Silicon provienen de READMEs de autores de ports o de un blog comercial; ninguno es una medición independiente.

## 4. Voz principal vs. coros/armonías ("karaoke"), y modelos de de-reverb / de-echo

### Takeaway
Los separadores estándar devuelven **todas** las voces juntas (lead + coros + dobles), lo que deja una señal polifónica que confunde a los pitch trackers monofónicos; existen modelos "karaoke" comunitarios (Mel-Band/BS RoFormer de aufr33/viperx, becruily, gabox, frazer) que aíslan la voz principal con ~9.5–10.8 dB de SDR en el benchmark de MVSEP, pero la extracción de los coros en sí es mucho peor (~7 dB en el mejor caso). Hay modelos de de-reverb/de-echo disponibles, pero no encontré ninguna medición de si mejoran el pitch tracking.

### Cited Findings

**El problema**
- "Many current source separation systems tend to isolate all singing voices; the resulting polyphonic signal can severely reduce the accuracy of pitch trackers" [snippet; PDF bloqueado, no verificado] — [Jansson et al. 2019 (City, University of London)](https://openaccess.city.ac.uk/id/eprint/23669/1/1570532918.pdf)
- La separación en conjuntos vocales es difícil por el solapamiento de armónicos entre cantantes, por lo que la mayoría de los trabajos se limita a filtrar la voz principal [snippet] — [Source Separation for A Cappella Music](https://arxiv.org/html/2509.26580v1)
- En transcripción de letras, Whisper borra a tasas altas las voces de fondo y los vocables no léxicos, y una mejor separación no lo corrige — [Syed et al. 2025](https://arxiv.org/html/2506.15514)

**Modelos karaoke / lead-backing (comunitarios)**
- *MVSep Karaoke (lead/back vocals)*: "algorithm for extracting only lead vocals and everything else", basado en MelBand Roformer y SCNet; tiene un modo "Extract vocals first" que deja los coros en un archivo aparte. SDR en el benchmark de MVSEP (dataset no nombrado) **[leaderboard comunitario]** — [mvsep.com/algorithms](https://mvsep.com/algorithms):
  - BS Roformer 124 bands (MVSep Team): lead 10.77 / back 7.03 / back+instrumental 16.10
  - MelBand Roformer fusionado (gabox + aufr33/viperx): lead 9.85 / back+instrumental 15.23
  - MDX-B Karaoke "extract from vocals": lead 8.28 / back 4.46
- Novedades de MVSEP del 15 sept. 2025: modelo de gabox (lead 9.67), fusión gabox/aufr33/viperx (9.85), SCNet XL IHF de becruily (9.53, "handles some tracks better where other models performed worse") y BS Roformer de frazer + becruily (10.11, "currently the highest quality model available" a esa fecha); no reporta SDR de coros — [MVSEP news 64](https://mvsep.com/news/64?lang=en)
- *MDX-B Karaoke* (proyecto UVR): lead 6.81 corriendo sobre la pista completa (Type 0) y 7.94 separando voces primero (Type 1); coros 1.88; modelos VR previos (UVR HP-KAROKEE-MSB2-3BAND) 6.46 — [mvsep.com/algorithms](https://mvsep.com/algorithms)
- Checkpoint descargable: `mel_band_roformer_karaoke_aufr33_viperx_sdr_10.1956.ckpt` en Hugging Face [snippet] — [jarredou/aufr33-viperx-karaoke-melroformer-model](https://huggingface.co/jarredou/aufr33-viperx-karaoke-melroformer-model/tree/main)
- Las cifras de un mismo modelo varían entre capturas de MVSEP (aufr33/viperx 10.36 en una página vs. 9.45 en otra; becruily 10.47 vs. 9.61) [snippet] — [mvsep.com/algorithms/76](https://mvsep.com/algorithms/76)
- python-audio-separator incluye un preset de ensemble karaoke (3 modelos, `avg_wave`) y nota que los modelos MelBand karaoke usan `num_overlap` 4 u 8 — [python-audio-separator](https://github.com/nomadkaraoke/python-audio-separator)

**Trabajos académicos**
- *MedleyVox: An Evaluation Dataset for Multiple Singing Voices Separation*, Jeon, Moon, Choi, Chon, Lee, ICASSP 2023: define cuatro problemas (unison, duet, main vs. rest, N-singing), propone una estrategia para armar mezclas multi-cantante desde datasets de un solo cantante y una red de super-resolución (iSRNet) entrenada junto con Conv-TasNet; código en `github.com/jeonchangbin49/MedleyVox` — [arXiv 2211.07302](https://arxiv.org/abs/2211.07302)
- Los autores de MedleyVox no publicaron pesos; Cyru5 reentrenó el modelo y liberó pesos, que MVSEP ofrece como "MedleyVox (Multi-singer separation)" sin métricas — [mvsep.com/algorithms](https://mvsep.com/algorithms)
- *Lead Vocal Separation from Vocal Ensemble Mixtures Using Phoneme Alignment*, Narahata, Nakamura, Saito, Saruwatari, APSIPA ASC 2026 (arXiv 6 sept. 2026): BS-RoFormer condicionado por FiLM con etiquetas de fonemas por frame de la voz principal; mejora sobre el baseline solo-audio y sobre condicionar solo con actividad canto/silencio; el beneficio crece cuando menos de las otras voces comparten el fonema del lead — [arXiv 2609.06488](https://arxiv.org/abs/2609.06488)
- *Singer separation for karaoke content generation* (arXiv 2110.06707) apareció en la búsqueda pero no fue revisado — [arXiv 2110.06707](https://arxiv.org/html/2110.06707v4)

**De-reverb / de-echo**
- Pesos listados en MSST: MelBand Roformer dereverb de anvuew (el nombre del archivo incluye `sdr_19.1729`) y MelBand Roformer Vocals DeReverb/DeEcho de SUC-DriverOld (SDR 10.01 para la señal seca); dataset de evaluación no indicado — [MSST pretrained_models.md](https://github.com/ZFTurbo/Music-Source-Separation-Training/blob/main/docs/pretrained_models.md)
- UVR VR incluye "special models for karaoke, piano, removing reverberation effects, etc." (sin métricas); también hay un MelBand denoise de aufr33 (27.99) — [mvsep.com/algorithms](https://mvsep.com/algorithms); [AEmotionStudio/roformer-models](https://huggingface.co/AEmotionStudio/roformer-models/blob/main/README.md)
- Los separadores previos suelen conservar la reverb en el stem vocal extraído [snippet] — [arXiv 2211.15948](https://arxiv.org/pdf/2211.15948.pdf)
- Efecto de la reverb en el pitch de voz cantada: un estudio comparativo de extractores de pitch reporta que la reverberación empeora el *gross pitch error* en la mayoría de los métodos aun con tiempos de reverberación moderados, mientras que el *fine pitch error* sube solo ~3–5 cents; YIN es el más afectado [snippet] — [arXiv 1912.12609](https://arxiv.org/pdf/1912.12609)
- La reverberación deja "colas" en las trayectorias de pitch [snippet] — [arXiv 2604.01541](https://arxiv.org/pdf/2604.01541)

### Inferences
- Para una app de canto, separar lead de coros importa más que ganar 0.5 dB de SDR en el separador principal: en estribillos con armonías, un stem "vocals" estándar contiene varias f0 simultáneas y un tracker monofónico va a saltar entre voces o reportar la armonía.
- El pipeline razonable es en cascada: (1) voz vs. acompañamiento con un RoFormer; (2) modelo karaoke sobre el stem vocal para quedarse con el lead. El dato de MDX-B (6.81 sobre la mezcla vs. 7.94 separando voces primero) respalda que la cascada rinde mejor que aplicar el modelo karaoke directo a la mezcla.
- El SDR de lead (~10–10.8) es 1.5–2 dB menor que el de voz total (~12.3) en el mismo ecosistema, y el de coros es muy bajo (≤ 7): cabe esperar errores justamente en dobles al unísono y armonías cercanas, donde el contorno de pitch del lead es más difícil de aislar.
- El trabajo de APSIPA 2026 sugiere que, si la app ya dispone de letra alineada, condicionar la separación del lead con fonemas es una vía de mejora; hoy es investigación, sin pesos públicos conocidos.
- Sobre de-reverb: dado que la reverb afecta sobre todo errores gruesos y decisiones de voicing (colas tras el final de nota) y no la afinación fina, un de-reverb podría ayudar más a la **segmentación de notas** (offsets) que al valor de pitch; es una hipótesis a validar, no un resultado.

### Gaps
- No encontré ningún paper ni benchmark que mida pitch tracking / transcripción con vs. sin modelo karaoke, ni con vs. sin de-reverb/de-echo sobre voces separadas. Es el hueco más relevante para el proyecto y habría que medirlo internamente.
- No verifiqué los "UVR BVE" (Back Vocal Extractor) por nombre: no aparecieron en las fuentes consultadas; los equivalentes actuales parecen ser los modelos karaoke MelBand/BS RoFormer.
- MVSEP no nombra el dataset del benchmark karaoke y sus cifras cambian entre capturas; no hay benchmark académico estándar para lead vs. backing salvo MedleyVox (cuyas cifras numéricas no extraje).
- No obtuve los SDR ni los datasets del paper de APSIPA 2026 (solo el abstract).
- Licencias de los checkpoints karaoke y de-reverb: no verificadas.

## 5. Artefactos de separación y su efecto en pitch tracking / transcripción

### Takeaway
La evidencia cuantitativa dice tres cosas: (1) separar antes ayuda a los trackers monofónicos frente a correrlos sobre la mezcla; (2) aun así se pierde precisión respecto de la voz limpia (CREPE en MIR-1K: 95.7% RPA sobre stems limpios vs. 91.1% sobre voces separadas con Spleeter) y mejores separadores recortan esa brecha de forma monótona; (3) modelos que estiman el pitch vocal **directamente desde la mezcla** (RMVPE) o conjuntamente con la separación (MAJL, Mel-RoFormer afinado para transcripción) igualan o superan al pipeline separación → tracker. No encontré estudios que evalúen los RoFormers de 2023–2026 como front-end de pitch.

### Cited Findings

**Pipeline (separar → trackear) vs. voz limpia vs. modelos directos**
- *RMVPE: A Robust Model for Vocal Pitch Estimation in Polyphonic Music*, Wei, Cao, Dan, Chen, Interspeech 2023. Sostiene que en el enfoque pipeline "the performance of vocal pitch estimation is affected by the music source separation models" — [arXiv 2306.15412](https://arxiv.org/html/2306.15412v2); [ISCA archive](https://www.isca-archive.org/interspeech_2023/wei23b_interspeech.pdf)
- Tabla 1 de RMVPE (datasets polifónicos; pYIN, CREPE y HARMOF0 corren sobre voces separadas con **Spleeter**; RPA / RCA / OA en %) — [arXiv 2306.15412](https://arxiv.org/html/2306.15412v2):

| Método | MIR-1K | MIR_ST500 | Cmedia |
|---|---|---|---|
| pYIN sobre Spleeter | 77.29 / 77.86 / 71.79 | 63.85 / 65.01 / 65.27 | 59.69 / 60.92 / 60.25 |
| CREPE sobre Spleeter | 91.05 / 92.16 / 88.71 | 81.61 / 82.36 / 76.59 | 74.61 / 75.05 / 75.19 |
| HARMOF0 sobre Spleeter | 88.63 / 88.97 / 87.64 | 83.00 / 83.35 / 81.80 | 79.08 / 79.64 / 81.83 |
| JDC (directo sobre mezcla) | 82.28 / 82.98 / 78.61 | 80.09 / 80.38 / 82.86 | 79.00 / 79.25 / 82.64 |
| RMVPE (directo sobre mezcla) | **95.42 / 95.84 / 91.86** | **89.32 / 89.84 / 84.54** | **83.57 / 84.04 / 85.09** |

- Sobre voces **limpias** de MIR-1K: CREPE 95.66 / 96.52 / 95.56; HARMOF0 96.07 / 96.58 / 96.31; pYIN 74.71 / 74.99 / 79.07; RMVPE_Vocal 97.27 / 97.28 / 96.70 — [arXiv 2306.15412](https://arxiv.org/html/2306.15412v2)
- Robustez a interferencia residual (MIR-1K + ruido a 0 dB SNR, RPA): con ruido tipo "pub" (voces y ambiente) CREPE cae a 61.22, HARMOF0 a 61.62, pYIN a 40.80, mientras RMVPE_Poly mantiene 86.26; de 10 dB a 0 dB CREPE pierde 29.67 puntos de RPA con ruido "pub" y RMVPE 10.07 — [arXiv 2306.15412](https://arxiv.org/html/2306.15412v2)

**Mejor separador ⇒ mejor pitch (misma etapa de tracking)**
- *MAJL: A Model-Agnostic Joint Learning Framework for Music Source Separation and Pitch Estimation*, Wei, Yuan, Zhang, Dai, Chen, ACM Multimedia 2024. Afirma que "poor predictions of music source separation can lead to poor pitch estimation results" y que los pipelines entrenan ambos modelos por separado con datasets distintos, lo que produce un desajuste de distribución — [arXiv 2501.03689](https://arxiv.org/html/2501.03689v1)
- Tablas de MAJL (SDR de voz / RPA / RCA) — [arXiv 2501.03689](https://arxiv.org/html/2501.03689v1):

| Sistema | MIR-1K SDR | MIR-1K RPA / RCA | MedleyDB SDR | MedleyDB RPA / RCA |
|---|---|---|---|---|
| JDC (directo) | — | 87.47 / 88.00 | — | 69.58 / 77.15 |
| U-Net + CREPE | 11.43 | 89.28 / 90.41 | 5.06 | 72.65 / 74.98 |
| ResUNetDecouple+ + CREPE | 12.06 | 91.40 / 92.07 | 5.54 | 74.62 / 76.29 |
| BandSplitRNN + CREPE | 12.20 | 92.14 / 92.69 | 5.96 | 75.38 / 77.09 |
| MAJL (conjunto, mejor config. con ResUNet) | 12.98 | 94.11 / 94.38 | 7.18 | 78.38 / 83.21 |
| MAJL (conjunto, mejor config. con BSRNN) | 13.17 | 94.67 / 95.03 | 7.98 | 79.89 / 82.36 |

- En MIR_ST500 (pitch desde mezcla, RPA / RCA): JDC 80.09 / 80.38; U-Net + CREPE 81.61 / 82.36; ResUNetDecouple+ + CREPE 81.96 / 82.43; ResUNetDecouple+ + HARMOF0 82.78 / 82.99; MAJL Stage I 84.49 / 85.26 — [arXiv 2501.03689](https://arxiv.org/html/2501.03689v1)
- DJCM (2024) también entrena conjuntamente separación y pitch vocal y reporta mejoras en SDR y Overall Accuracy [snippet] — [arXiv 2401.03856](https://www.arxiv.org/abs/2401.03856?context=cs)

**Degradación respecto de la voz limpia y causas**
- Estudio de 2019 con U-Net (iKala): OA y RPA "considerably decrease for all three algorithms" (CREPE, pYIN, Deep Salience) al pasar de voces limpias a voces separadas; los trackers fallan por sonidos con altura residuales o interferencia de fondo [snippet; PDF bloqueado. Título atribuido de memoria: "Joint Singing Voice Separation and F0 Estimation with Deep U-Net Architectures", Jansson, Bittner, Ewert, Weyde, EUSIPCO 2019 — sin verificar] — [City Research Online](https://openaccess.city.ac.uk/id/eprint/23669/1/1570532918.pdf)
- Una tesis de 2021 (Stillings) encontró que CREPE y SPICE son "significantly better in pitch accuracy on the source-separated vocal tracks compared to the polyphonic mixes" [snippet] — [Zenodo](https://zenodo.org/record/5554724/files/2021-Logan-Stillings.pdf)

**Separación como pre-entrenamiento para transcripción de melodía vocal**
- Mel-RoFormer (2024): preentrena un separador vocal (24 kHz mono) y lo afina para transcripción reemplazando el head; el fine-tuning converge en menos de 15K pasos, mientras que entrenar desde cero requiere ~50K y da "significantly inferior performance" (sin números para el caso desde cero) — [Mel-RoFormer 2024](https://arxiv.org/html/2409.04702v1)
- Resultados en MIR-ST500 (F-measure COn / COnP / COnPOff, mir_eval, 50 cents y 50 ms): Efficient-b1 .754 / .666 / .458; JDCnote .762 / .697 / .422; SpecTNT .801 / .778 / .550; Mel-RoF-small (14.5M) .807 / .786 / .609; **Mel-RoF-large (64.6M) .819 / .798 / .625** (+7.5 puntos de COnPOff sobre SpecTNT). En POP909 (80 ms): Mel-RoF-large .869 / .842 / .486 — [Mel-RoFormer 2024](https://arxiv.org/html/2409.04702v1)
- El repositorio oficial de MIR-ST500 (ICASSP 2021) incluye un paso opcional de separación con Spleeter antes de transcribir, y entrena/evalúa sobre esas voces separadas [snippet] — [singing_transcription_ICASSP2021](https://github.com/york135/singing_transcription_ICASSP2021)

**Transcripción y alineación de letras (tarea vecina)**
- *Exploiting Music Source Separation for Automatic Lyrics Transcription with Whisper*, Syed, Meresman Higgs, Cífka, Sandler (QMUL / AudioShake), arXiv junio 2025. Solo evalúa Hybrid Demucs `mdx` y `mdx_extra`. WER (%) — [arXiv 2506.15514](https://arxiv.org/html/2506.15514):

| Dataset (short-form) | Mezcla original | `mdx` | `mdx_extra` | Stem vocal real |
|---|---|---|---|---|
| Jam-ALT | 20.99 | 21.17 | 21.08 | n/d |
| MUSDB-ALT | 23.59 | 23.98 | 20.00 | 14.19 |

- En long-form con `mdx_extra`: MUSDB-ALT 25.82 → 21.90 (segmentación nativa) y 22.72 → 20.07 (RMS-VAD); Jam-ALT prácticamente sin cambio (23.02 → 22.87; 20.35 → 20.72). Usar las voces separadas para derivar fronteras de segmentos (RMS-VAD) mejora el WER en ambos casos — [arXiv 2506.15514](https://arxiv.org/html/2506.15514)
- Advertencia de los autores: `mdx_extra` fue entrenado con las canciones de MUSDB, así que su ganancia en MUSDB-ALT puede estar sobreestimada; la brecha con el stem real (20.00 vs. 14.19) queda abierta. Señalan que el efecto de la separación "has not been systematically investigated" — [arXiv 2506.15514](https://arxiv.org/html/2506.15514)
- En alineación audio-letra de bajos recursos, la salida del separador (compararon Spleeter y Demucs) "has a direct effect on the performance of decoding" [snippet] — [arXiv 2102.09202](https://arxiv.org/pdf/2102.09202)

**Trackers recientes**
- FCPE (2025) reporta 96.79% RPA en MIR-1K, sobre material monofónico/limpio [snippet] — [arXiv 2509.15140](https://arxiv.org/html/2509.15140v1)

### Inferences
- Cuantificación de la "penalidad de separación" con datos de RMVPE (inferencia propia cruzando sus Tablas 1 y 3): CREPE pierde ~4.6 puntos de RPA en MIR-1K al pasar de voz limpia (95.66) a voz separada con Spleeter (91.05); HARMOF0 pierde ~7.4 (96.07 → 88.63). Con un separador de 2019 (~6.9 dB en MUSDB18) el front-end, no el tracker, es el factor limitante.
- Relación SDR → RPA con el tracker fijo (CREPE, datos de MAJL): MIR-1K 11.43 → 12.06 → 12.20 dB da 89.28 → 91.40 → 92.14 RPA; MedleyDB 5.06 → 5.54 → 5.96 dB da 72.65 → 74.62 → 75.38. Es monótona y del orden de 2–4 puntos de RPA por dB en este rango, lo que hace plausible (no demostrado) que pasar de Spleeter/Demucs a un RoFormer (+3 a +5 dB) cierre buena parte de la brecha con la voz limpia.
- El "U-Net" de MAJL probablemente sea Spleeter: su "U-Net + CREPE" en MIR_ST500 (81.61 / 82.36) coincide exactamente con "CREPE sobre Spleeter" de RMVPE (mismos autores principales).
- RMVPE sobre la mezcla (89.32 RPA en MIR_ST500) supera a todos los pipelines publicados con separadores viejos (≤ 83.0). Para la app esto implica evaluar tres configuraciones y no asumir que separar es obligatorio: (a) RMVPE directo sobre la mezcla; (b) RoFormer → tracker monofónico (CREPE/FCPE/RMVPE_Vocal); (c) RoFormer → RMVPE, que es robusto a la interferencia residual.
- Tipos de artefacto y efecto esperable en pitch (razonamiento propio, apoyado en lo anterior): el *bleed* de instrumentos con altura (guitarra, sintetizador, coros) provoca saltos de f0 y falsos positivos de voicing, y es lo más dañino para trackers frágiles (caída de CREPE con ruido "pub"); la pérdida de armónicos o el *musical noise* afectan más al timbre que a la f0 mientras sobreviva el fundamental o un par de armónicos; los errores de voicing en silencios (residuo de bajo nivel) se mitigan con un umbral de energía o un VAD sobre el stem. Ninguna fuente consultada desagrega el error de pitch por tipo de artefacto.
- El resultado de Whisper muestra que el beneficio de separar depende del dataset y del modelo aguas abajo: un modelo robusto entrenado con audio "sucio" puede no ganar nada (Jam-ALT), igual que RMVPE para pitch. Pero también muestra que la separación sirve para segmentar (VAD), lo cual es directamente útil para delimitar frases cantadas.
- Para la app, donde importa el contorno fino (vibrato, portamento, afinación en cents), las métricas de nota (COnPOff) y RPA a 50 cents son cotas gruesas: ningún trabajo consultado reporta error en cents del contorno tras separar.

### Gaps
- No encontré ninguna evaluación publicada de pitch/melodía que use **BS-RoFormer, Mel-RoFormer o HTDemucs** como front-end frente a la mezcla o a la voz limpia; toda la evidencia de pipeline usa Spleeter, U-Net, ResUNetDecouple+ o BSRNN. Es el experimento que habría que correr.
- No recuperé los números exactos del estudio de 2019 sobre iKala (PDF bloqueado por protección anti-bots) ni los de la tesis de Stillings 2021.
- No encontré la comparación con/sin separación en el paper original de MIR-ST500, ni resultados de ROSVOT u otros sistemas de transcripción de canto que reporten ganancias atribuibles a Demucs.
- No hay fuentes que midan el efecto por tipo de artefacto (bleed, musical noise, armónicos faltantes, fase) sobre la f0; lo anotado en Inferences es razonamiento, no medición.
- No hay datos sobre fidelidad del contorno en cents (vibrato/portamento) tras la separación.
- No encontré un cara a cara de RMVPE-sobre-mezcla contra RoFormer + tracker en el mismo test set.

## 6. Efecto de la entrada con pérdida (mp3 128–320 kbps, audio de YouTube) y de la frecuencia de muestreo

### Takeaway
La única medición directa encontrada (informal, htdemucs_ft, 20 clips) indica que MP3 a 192–320 kbps y AAC a 256 kbps cuestan ≤ 0.1 dB de SDR vocal y MP3 a 128 kbps ~0.4 dB: un efecto mucho menor que la diferencia entre modelos. La voz se separa bien incluso a 24 kHz mono (Mel-RoFormer large: 12.69 dB), así que ni el ancho de banda ni el estéreo son críticos para el caso de uso; no encontré estudios específicos sobre audio de YouTube.

### Cited Findings
- Benchmark de formatos (Aaron Michaels, sitio Stem Splitter, 14 mar. 2026): htdemucs_ft, 20 pistas de MUSDB18-7s (clips de 7 s), SDR BSSEval v4 con mir_eval, cada mezcla recodificada con ffmpeg y decodificada a WAV antes de separar, Apple M4 MPS — **fuente no revisada por pares** — [stemsplitter format-quality](https://stemsplitter.github.io/research/format-quality/):

| Formato de entrada | SDR voces | SDR medio | Δ medio vs. WAV 24-bit |
|---|---|---|---|
| WAV 24-bit | 8.86 | 8.04 | — |
| WAV 16-bit | 8.86 | 8.04 | 0 |
| MP3 320 kbps | 8.82 | 7.99 | −0.05 |
| MP3 192 kbps | 8.78 | 7.98 | −0.06 |
| AAC 256 kbps | 8.78 | 7.99 | −0.05 |
| MP3 128 kbps | 8.49 | 7.80 | −0.24 |

- Las voces son el stem que más cae a 128 kbps (8.86 → 8.49). El autor advierte que los clips de 7 s agregan varianza y que los valores absolutos son "indicative rather than definitive", pero que las diferencias relativas son confiables porque todos los formatos se probaron sobre los mismos clips. No probó FLAC, OGG/Opus ni MP3 256 — [stemsplitter format-quality](https://stemsplitter.github.io/research/format-quality/)
- El MUSDB18 original **ya es un dataset comprimido**: stems en formato Native Instruments (.mp4) con cada stream "encoded in AAC @256kbps" y un ancho de banda "limited to 16 kHz"; MUSDB18-HQ es idéntico pero en WAV sin comprimir, con banda hasta 22 kHz — [sigsep MUSDB18](https://sigsep.github.io/datasets/musdb.html)
- Open-Unmix `umx` se entrenó con el MUSDB18 comprimido (banda limitada a 16 kHz) y `umxl` con un dataset privado de stems comprimidos; el SDR vocal de `umx` (6.32) es prácticamente igual al de `umxhq` (6.25) — [open-unmix-pytorch](https://github.com/sigsep/open-unmix-pytorch)
- Frecuencia de muestreo y canales: Mel-RoFormer a 24 kHz mono alcanza 12.69 dB de SDR vocal (large, 50.7M) y 11.01 dB (small, 9.1M) en MUSDB18-HQ, entrenado con MUSDB18-HQ + MoisesDB — [Mel-RoFormer 2024](https://arxiv.org/html/2409.04702v1)
- En un trabajo de *informed source separation*, aun con la señal comprimida a 256 kbps la mejora de SDR es casi igual al caso sin comprimir, y a 128 kbps se degrada levemente pero se mantiene [snippet; contexto distinto: ejemplos "amigables" para el separador] — [Amicable examples for informed source separation](https://arxiv.org/pdf/2110.05059)
- Sonoridad/masterización (otra forma de degradación de música comercial): Jeon y Lee construyeron musdb-L y musdb-XL aplicando un limitador al test de musdb-hq y encontraron que las redes entrenadas con musdb-hq están sobreajustadas y se degradan con música fuerte y muy comprimida dinámicamente; Demucs v3-A pasa de 7.88 (hq) a 7.62 (XL) [snippet] — [Towards robust music source separation on loud commercial music](https://arxiv.org/pdf/2208.14355)
- MSRBench argumenta que los benchmarks existentes no evalúan los modelos bajo degradaciones reales como compresión con códecs, y agrega degradaciones con códecs neuronales (DAC, Encodec) [snippet] — [MSRBench](https://arxiv.org/html/2510.10995v1)
- Restauración previa: Apollo (Li y Luo, ICASSP 2025) es un modelo generativo para restaurar audio degradado por códecs, sobre todo en frecuencias medias y altas, y está integrado en UVR — [arXiv 2409.08514](https://arxiv.org/abs/2409.08514); [UVR README](https://raw.githubusercontent.com/Anjok07/ultimatevocalremovergui/master/README.md)

### Inferences
- Para la app, aceptar mp3 de 192 kbps o más como entrada no debería afectar de forma medible la separación ni el pitch; a 128 kbps hay una caída chica (~0.4 dB en voces) que, según la relación SDR → RPA de la sección 5, equivaldría a del orden de 1 punto de RPA o menos (estimación propia, no medida).
- El recorte de banda típico de los códecs con pérdida (≈16 kHz, como el del propio MUSDB18) es irrelevante para f0: el fundamental de la voz cantada y los armónicos que usan los trackers están muy por debajo. El resultado de Mel-RoFormer a 24 kHz mono (banda útil hasta 12 kHz) lo respalda: se puede **remuestrear a 24 kHz mono antes de separar** sin sacrificar calidad vocal, ahorrando cómputo, si se dispusiera de un modelo entrenado así (los públicos son de 44.1 kHz estéreo).
- Los modelos comunitarios vigentes esperan 44.1 kHz estéreo; lo correcto es remuestrear la entrada a 44.1 kHz y no alimentar 48 kHz (YouTube/Opus) directamente. Esto es práctica de ingeniería; no encontré una medición del efecto del desajuste de sample rate.
- No conviene anteponer un restaurador tipo Apollo: es generativo y puede inventar contenido de alta frecuencia; para pitch no aporta y agrega costo y riesgo.
- La degradación por masterización fuerte (limitador) es del mismo orden (0.1–0.5 dB) que la de MP3 a 128 kbps: en música comercial moderna ambas son efectos de segundo orden frente a la elección del modelo y al problema de los coros.

### Gaps
- No encontré ningún estudio (ni académico ni informal) específico sobre audio de YouTube (Opus ~128–160 kbps / AAC 128 kbps) como entrada de separadores; la extrapolación desde MP3/AAC es razonable pero no está medida.
- No hay mediciones para bitrates por debajo de 128 kbps, ni para Opus/Vorbis, ni para transcodificaciones encadenadas (mp3 → YouTube → descarga).
- El único benchmark directo usa htdemucs_ft y clips de 7 s; no hay datos equivalentes para RoFormers, que podrían ser más o menos sensibles.
- No encontré mediciones del efecto de la compresión con pérdida directamente sobre la precisión de pitch tras la separación.
- No verifiqué el corte de frecuencia de los modelos de Spleeter (11 kHz vs. 16 kHz): el README consultado no lo menciona.
