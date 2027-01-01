# My voice tool

Turns Bengali, Hindi and English text into speech on your own computer. No credits and no limit.

```bash
pip install -r requirements.txt
python3 voice.py setup     # once
python3 voice.py web       # then open http://127.0.0.1:8765
python3 voice.py say -f story.txt -o story.mp3   # also writes story.srt subtitles
```

Needs Python 3.12 or newer, and `ffmpeg` for mp3 files.

**Directing the voice.** Start a line with a voice and any of these settings:

```
[bn-woman speed=0.9 pause=0.8] এক গ্রামে একজন বৃদ্ধ মাঝি থাকতেন।
[bn-deep pitch=0.95] কে ওখানে?
```

`speed` 0.5 to 2, `pitch` 0.6 (deep) to 1.6 (high), `pause` seconds after each sentence. `python3 voice.py voices` lists the voices.
A word that comes out wrong goes in `words.txt`, spelled the way it should sound.

**Limits.** It cannot act out a feeling on request or copy a person's voice. Bengali has one real voice, a woman; `bn-deep` and `bn-child` are that voice lowered and raised.

**Voices used.** Hindi and English: Kokoro v1.0 (Apache 2.0). Bengali: the VITS female voice from mobassir94/comprehensive-bangla-tts (repository under MIT), trained on the IIT Madras Indic TTS recordings. The terms of those recordings were not checked; check them before using the Bengali voice in a video that earns money. Engine: sherpa-onnx.

Say in each video description that the voices are AI.
