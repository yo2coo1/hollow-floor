# Credits and licences

Every audio, image and font source used in Hollow Floor videos. Only CC0, public domain, permissive licences, or material made by this project.
Each render also writes `mix.sources.json` next to it, naming the exact sounds it used.

| What | Source | Licence |
|---|---|---|
| Sound library `sfx/*.ogg` (beds, footsteps, foley, hits, risers) | Generated with Earshot 1.0.0 (github.com/Leonxlnx/earshot) by `scripts/make_sfx_library.py`; exact sound and seed per file in `sfx/manifest.json` | Earshot output is free for commercial use; Earshot code is MIT |
| `sfx/bell_small_*.ogg`, `sfx/flashlight_click_*.ogg`, `sfx/wheel_squeak_*.ogg` | Made by procedural synthesis with sfxwright 0.6.1 (no model, no samples); recipe per sound in `sfx/manifest.json` | Own-made; free for commercial use |
| Electrical hum, legacy v2 effects | Synthesized in `hollowfloor/audio.py` (numpy) | Made by this project |
| Narration and character voices | Chatterbox (Resemble AI, MIT) cloning Kokoro voices (Apache-2.0), generated per video | Model licences MIT / Apache-2.0; no voice of a real person |
| Font `render/fonts/ArchivoBlack-Regular.ttf` | Archivo Black (Omnibus-Type) | SIL Open Font License 1.1 (`render/fonts/OFL-ArchivoBlack.txt`) |
| 3D scenes, characters, captions, thumbnails | Drawn in code (three.js, MIT) | Made by this project |
| Openverse / Freesound recordings | None used yet. Rule: CC0 only, logged here with the Freesound URL before use | CC0 |

No music, voices, footage or scripts from other channels are used.

## Illustrated pictures (from 2026-12)
Story pictures are generated for this channel by Google's Gemini image model (gemini-3.1-flash-lite-image) from our own
prompts. They are our own generated output (no third-party artwork, characters or styles are referenced) and are kept in
the private data repo, not here.
