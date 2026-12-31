# ifnation-youtube-channel-analysis

Source files for an original animated "What If You...?" YouTube story.

**Video 1:** *What If You Were the Last Person on Earth With Magic and Had to Hide It?* (38:44, five parts)

| Path | What it is |
| --- | --- |
| `script.txt`, `lines.json` | Final script |
| `shots.txt`, `scenes.txt` | Which picture goes with which line |
| `img/` | Art sheets (four pictures each) and character sheet |
| `audio/` | Narration and character voices |
| `align.json`, `cuts.json` | Word timings and line cut points |
| `docs/` | Title, description, tags, chapters, thumbnails, logo and banner |

## Build

Needs Python 3 with `numpy`, `Pillow` and `opencv-python-headless`, plus `ffmpeg`.

```bash
mkdir -p out/full
bash build.sh                                       # opening 88 seconds
for i in 1 2 3 4; do python3 render.py work & done  # pictures and captions
python3 mix.py                                      # voices, music, effects
bash finish.sh                                      # joins everything
```

Music and sound effects are not in this repository. Before building, put these in `audio/`:
`music`, `m_play`, `m_tense`, `m_tender`, `magic`, `bulb`, `crash`, `s_pop`, `s_glass`, `s_knock` (all `.mp3`).

Finished videos are not stored here because they are too large for GitHub.

The art and voices were made with the help of AI tools. The font is Luckiest Guy.
