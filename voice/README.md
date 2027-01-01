# My voice tool

Turns Bengali, Hindi and English text into speech on your own computer. No credits and no limit.

```bash
pip install -r requirements.txt
python3 voice.py setup     # once
pip install -r requirements-human.txt && python3 voice.py setup --human   # the human-like Bengali voice, 2.2 GB more
python3 voice.py web       # then open http://127.0.0.1:8765
python3 voice.py say -f story.txt -o story.mp3   # also writes story.srt subtitles
```

Needs Python 3.12 or newer, and `ffmpeg` for mp3 files.

**Directing the voice.** Start a line with a voice and any of these settings:

```
[bn-woman speed=0.9 pause=0.8] এক গ্রামে একজন বৃদ্ধ মাঝি থাকতেন।
[bn-human mood=angry] বেরিয়ে যাও এখান থেকে!
```

`speed` 0.5 to 2, `pitch` 0.6 (deep) to 1.6 (high), `pause` seconds after each sentence, `mood` calm, angry, sad, happy, afraid or clear (human-like voices only). `python3 voice.py voices` lists the voices.
A word that comes out wrong goes in `words.txt`, spelled the way it should sound.

**The human-like voice.** `bn-human` needs about 8 GB of memory and, without a graphics card, ten to twenty times as long as the speech it makes. It can say a phrase twice or swallow a word, so transcribe and check every recording. `bn-woman`, `bn-deep` and `bn-child` are quick but sound like a machine.

**Your own voice.** Put a clean recording of 8 to 12 seconds in `my_voices/name.wav` (24 kHz, mono, 16-bit) and its exact words in `my_voices/name.txt`. It appears as `my-name`. Git ignores that folder. Only your own voice, or that of someone who has clearly agreed.

**Voices used.** Hindi and English: Kokoro v1.0 (Apache 2.0). Bengali: the VITS female voice from mobassir94/comprehensive-bangla-tts (repository under MIT), trained on the IIT Madras Indic TTS recordings. The terms of those recordings were not checked; check them before using the Bengali voice in a video that earns money. Human-like Bengali: svara-tts-voiceclone-beta (Apache 2.0) with the SNAC codec (MIT); its sample `bn_human.wav` was made by svara-tts itself and is no real person's recording. The terms of the recordings svara was trained on were not checked separately. Engines: sherpa-onnx, llama.cpp.

Say in each video description that the voices are AI.
