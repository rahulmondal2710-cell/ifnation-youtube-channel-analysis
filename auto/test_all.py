#!/usr/bin/env python3
"""Runs every test file, side by side. Each one has its own folders and ports, so they do not meet.

  python3 test_all.py [times]
"""
import subprocess, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
bad = False
for turn in range(int(sys.argv[1]) if len(sys.argv) > 1 else 1):
    start = time.time()
    jobs = {f.name: subprocess.Popen([sys.executable, '-W', 'ignore', str(f)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors='replace') for f in sorted(HERE.glob('test_*.py')) if f.name != Path(__file__).name}
    for name, p in jobs.items():
        out = p.communicate()[0].strip().splitlines()
        ok = not p.returncode and bool(out) and out[-1].startswith('OK')
        bad = bad or not ok
        print(f'{name}: ' + (' '.join(x for x in out if x.startswith('Ran ')) + ' ' + out[-1] if ok else '\n'.join(out[-60:])), flush=True)
    print(f'turn {turn + 1}: {time.time() - start:.0f} s', flush=True)
sys.exit(bad)
