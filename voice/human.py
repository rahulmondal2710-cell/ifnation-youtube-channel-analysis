"""The human-like Bengali voice: svara-tts-voiceclone-beta, which copies the voice in a short recording and can show feeling."""
import os, subprocess, wave

import numpy as np

MODEL, CODEC = 'svara-tts-voiceclone-beta.Q4_K_M.gguf', 'snac_24khz.bin'
FILES = {
    MODEL: ('https://huggingface.co/mradermacher/svara-tts-voiceclone-beta-GGUF/resolve/main/' + MODEL,
            '83bdc704aae85c1dc4953e07b8b0a816d936ce82ec5628804f0439b9e8331e03'),
    CODEC: ('https://huggingface.co/hubertsiuzdak/snac_24khz/resolve/main/pytorch_model.bin',
            '4b8164cc6606bfa627f1a784734c1e539891518f1191ed9194fe1e3b9b4bff40'),
}
CODEC_CONFIG = dict(sampling_rate=24000, encoder_dim=48, encoder_rates=[2, 4, 8, 8], decoder_dim=1024, decoder_rates=[8, 8, 4, 2],
                    attn_window_size=None, codebook_size=4096, codebook_dim=8, vq_strides=[4, 2, 1], noise=True, depthwise=True)
# mood: (the model's word for it, longest believable seconds for one letter)
MOODS = {'calm': ('neutral', .17), 'angry': ('anger', .17), 'sad': ('sad', .30), 'happy': ('happy', .17), 'afraid': ('fear', .20), 'clear': ('clear', .17)}
AUDIO, END = 128266, {128258, 128262, 128001, 128009}


class Human:
    def __init__(self, models):
        import torch
        if not hasattr(torch.jit, 'script'):  # newest torch dropped it; snac only uses it for speed
            torch.jit.script = lambda f: f
        from llama_cpp import Llama
        from snac import SNAC
        self.torch = torch
        self.llm = Llama(str(models / MODEL), n_ctx=3072, n_threads=os.cpu_count(), verbose=False)
        self.codec = SNAC(**CODEC_CONFIG)
        self.codec.load_state_dict(torch.load(models / CODEC, map_location='cpu', weights_only=True))
        self.codec.eval()
        self.known = {}

    def turn(self, text):
        return [128259, 156939] + self.llm.tokenize(text.encode(), add_bos=False, special=False) + [128260, 128009]

    def reference(self, path):
        """A 24 kHz mono wav, with the words it says in a .txt beside it."""
        if path not in self.known:
            with wave.open(str(path)) as w:
                if (w.getframerate(), w.getnchannels(), w.getsampwidth()) != (24000, 1, 2):
                    raise ValueError(f'{path.name} must be a 24 kHz, mono, 16-bit wav.')
                if w.getnframes() > 24000 * 13:
                    raise ValueError(f'{path.name} must be 13 seconds or shorter.')
                x = np.frombuffer(w.readframes(w.getnframes()), '<i2').astype('f4') / 32768
            with self.torch.inference_mode():
                a, b, c = (z[0].numpy() for z in self.codec.encode(self.torch.tensor(x)[None, None]))
            b, c = b.reshape(-1, 2), c.reshape(-1, 4)
            codes = np.stack([a, b[:, 0], c[:, 0], c[:, 1], b[:, 1], c[:, 2], c[:, 3]], 1) + np.arange(7) * 4096 + AUDIO
            self.known[path] = self.turn(path.with_suffix('.txt').read_text('utf-8').strip()) + [128261, 128257] + codes.ravel().tolist() + [128258, 128262, 128009]
        return self.known[path]

    def speak(self, text, path, mood='calm'):
        tag, pace = MOODS[mood]
        tags = self.llm.tokenize(f' <{tag}>'.encode(), add_bos=False, special=True)
        said = self.turn(text)
        prompt = [128000] + self.reference(path) + said[:-2] + tags + said[-2:] + [128261, 128257]
        # the model sometimes says a phrase twice: stop a take that runs too long, and try again
        limit, best = int((1.5 + pace * len(text)) * 84), None
        limit = min(limit, self.llm.n_ctx() - len(prompt) - 8)
        for seed in range(5, 8):
            self.llm.set_seed(seed)
            codes, done = [], False
            for t in self.llm.generate(prompt, temp=.6, top_p=.9, top_k=0, repeat_penalty=1.1, reset=True):
                done = t in END
                if done or len(codes) >= limit:
                    break
                if t >= AUDIO:
                    codes.append(t - AUDIO)
            if len(codes) >= 14:
                best = codes
                if done:
                    break
        if not best:
            raise RuntimeError(f'The voice could not read: {text!r}')
        c = np.array(best[:len(best) // 7 * 7]).reshape(-1, 7) - np.arange(7) * 4096
        c = c.clip(0, 4095)
        z = [self.torch.tensor(v.copy())[None] for v in (c[:, 0], c[:, [1, 4]].ravel(), c[:, [2, 3, 5, 6]].ravel())]
        with self.torch.inference_mode():
            return self.codec.decode(z)[0, 0].numpy()


def bend(x, speed, pitch):
    """Change pace and depth of finished speech."""
    if speed == pitch == 1:
        return x
    r = subprocess.run(['ffmpeg', '-loglevel', 'error', '-f', 'f32le', '-ar', '24000', '-ac', '1', '-i', '-', '-af',
                        f'asetrate={round(24000 * pitch)},aresample=24000,atempo={speed / pitch:.4f}', '-f', 'f32le', '-'],
                       input=x.astype('<f4').tobytes(), capture_output=True, check=True)
    return np.frombuffer(r.stdout, '<f4').copy()
