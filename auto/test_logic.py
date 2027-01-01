#!/usr/bin/env python3
"""Tests of logic.py with a small stand-in for the engine. Nothing leaves this computer, and auto.py is not needed.

  python3 auto/test_logic.py
"""
import csv, io, json, os, random, re, sqlite3, subprocess, sys, tempfile, threading, time, unicodedata, unittest
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import logic as L
from logic import MISSING, Box, Later, Stop, Wrong

T0 = datetime(2027, 1, 5, 10, 0, tzinfo=L.INDIA).timestamp()


def fill(v, ctx, missing):
    """As auto.fill(), with the two things that logic.py asks for: letters of every language in a name, and MISSING."""
    def look(path, alone):
        x = ctx
        for k in path.split('.'):
            if not isinstance(x, dict) or k not in x:
                if missing and alone and path.split('.')[0] in ctx:
                    return MISSING
                raise Wrong(f'Nothing is known as {{{path}}}')
            x = x[k]
        return x
    mark = r'\{([\w.\u0900-\u0dff\u200c\u200d]+)\}'
    if isinstance(v, dict):
        return {k: fill(x, ctx, missing) for k, x in v.items()}
    if isinstance(v, list):
        return [fill(x, ctx, missing) for x in v]
    if not isinstance(v, str):
        return v
    only = re.fullmatch(mark, v)
    return look(only[1], True) if only else re.sub(mark, lambda m: str(look(m[1], False)), v)


class Runner:
    """The part of the engine that logic.py needs: a list of runs, one step at a time, and what a step did written down with it."""
    def __init__(self, path=':memory:', kill=0):
        self.db = sqlite3.connect(path, isolation_level=None, check_same_thread=False, timeout=30)
        self.db.execute('PRAGMA journal_mode=WAL')
        self.db.execute('CREATE TABLE IF NOT EXISTS runs(id INTEGER PRIMARY KEY, steps TEXT, ctx TEXT, n INTEGER DEFAULT 0, state TEXT, mem TEXT, next REAL, tries INTEGER DEFAULT 0, note TEXT, made REAL)')
        L.prepare(self.db)
        if kill:  # the power goes just before SQL command number "kill"
            self.left = kill
            self.db.set_trace_callback(self.count)

    def __del__(self):
        self.db.close()

    def count(self, sql):
        self.left -= 1
        if not self.left:
            os._exit(9)

    def add(self, steps, ctx=None, now=T0):
        bad = [x for s in steps for x in L.faults(s)]
        if bad:
            raise Wrong('; '.join(bad))
        return self.db.execute("INSERT INTO runs(steps, ctx, state, mem, next, made) VALUES(?,?,'ready','{}',0,?)", (json.dumps(steps), json.dumps(ctx or {}), now)).lastrowid

    def run(self, rid):
        c = self.db.execute('SELECT id, steps, ctx, n, state, mem, next, tries, note, made FROM runs WHERE id=?', (rid,)).fetchone()
        return dict(zip('id steps ctx n state mem next tries note made'.split(), c))

    def step(self, rid, now=T0):
        r = self.run(rid)
        steps, ctx, n = json.loads(r['steps']), json.loads(r['ctx']), r['n']
        kind, box = L.STEPS[steps[n]['do']], Box(json.loads(r['mem']), f'{rid}-{r["made"]}', n, now, self.db)
        try:
            p = fill({k: v for k, v in steps[n].items() if k not in ('do', 'ask', 'go_on')}, ctx, kind.missing)
            if kind.shared:
                self.db.execute('BEGIN IMMEDIATE')
            out = kind.run(p, ctx, box)
            if isinstance(out, Stop):
                new = dict(state='stopped', note=out.reason)
            elif isinstance(out, Later):
                new = dict(state='ready', next=out.until, note=out.note, mem=json.dumps(box.mem))
            else:
                ctx[str(n + 1)] = out
                if steps[n].get('name'):
                    ctx[steps[n]['name']] = out
                new = dict(n=n + 1, ctx=json.dumps(ctx), mem='{}', next=0, state='done' if n + 1 == len(steps) else 'ready')
            self.db.execute(f'UPDATE runs SET {", ".join(k + "=?" for k in new)} WHERE id=?', (*new.values(), rid))
            if kind.shared:
                self.db.execute('COMMIT')
        except Exception as e:
            if self.db.in_transaction:
                self.db.execute('ROLLBACK')
            self.db.execute("UPDATE runs SET state='failed', note=? WHERE id=?", (f'{"" if isinstance(e, Wrong) else type(e).__name__}{e}', rid))
        return self.run(rid)

    def go(self, steps, ctx=None, now=T0):
        rid = self.add(steps, ctx, now)
        while self.run(rid)['state'] == 'ready':
            self.step(rid, now)
        r = self.run(rid)
        return r['state'], r['note'], json.loads(r['ctx'])

    def rows(self):
        return [json.loads(c) for c, in self.db.execute('SELECT cells FROM table_rows ORDER BY id')]


class Case(unittest.TestCase):
    def wrong(self, say, do, *a, **kw):
        """A clear Bengali message, and not one of Python's own errors."""
        with self.assertRaises(Wrong) as e:
            do(*a, **kw)
        self.assertRegex(str(e.exception), '[\u0980-\u09ff]')
        self.assertIn(say, str(e.exception))
        self.assertLess(len(str(e.exception)), 600)


def check(value, kind, want=None, **kw):
    """True when it goes on, False when it stops."""
    rule = {'value': value, 'is': kind, **({} if kind in L.ALONE else {'with': want})}
    out = L.run_filter({'rules': [rule], **kw}, {}, None)
    return not isinstance(out, Stop)


def form(action, value, **kw):
    return L.run_format({'action': action, 'value': value, **kw}, {}, None)


class Filter(Case):
    def test_every_condition_both_ways(self):
        for v, kind, w, yes in [
                ('গান', 'equals', 'গান', 1), ('গান', 'equals', 'গল্প', 0), ('গান', 'not_equals', 'গল্প', 1), ('গান', 'not_equals', 'গান', 0),
                ('আজকের গান', 'contains', 'গান', 1), ('গল্প', 'contains', 'গান', 0), ('PRICE?', 'contains', 'price', 1), (['a', 'b'], 'contains', 'b', 1), (['ab'], 'contains', 'b', 0),
                ('গান আজ', 'starts_with', 'গান', 1), ('আজ গান', 'starts_with', 'গান', 0), (5, 'greater', 4, 1), (4, 'greater', 4, 0), (3, 'less', 4, 1), (4, 'less', 4, 0),
                ('2027-01-04', 'before', '2027-01-05', 1), ('2027-01-05', 'before', '2027-01-05', 0), ('2027-01-06', 'after', '2027-01-05', 1), ('2027-01-05', 'after', '2027-01-05', 0)]:
            with self.subTest(v=v, kind=kind, w=w):
                self.assertEqual(check(v, kind, w), bool(yes))
        for v, yes in [('', 1), (' \n\u200b', 1), (None, 1), ([], 1), ({}, 1), (MISSING, 1), (0, 0), (False, 0), ('ক', 0), ([0], 0)]:
            self.assertEqual(check(v, 'empty'), bool(yes), v)
            self.assertEqual(check(v, 'not_empty'), not yes, v)

    def test_digits_of_three_scripts(self):
        for a, b in [('৫০০', 500), ('५००', '500'), ('১,০০,০০০', '100,000'), ('০.৫', 0.5), ('-৫', -5), ('\u2212৫', -5)]:
            self.assertTrue(check(a, 'equals', b), (a, b))
        self.assertTrue(check('১০', 'greater', '९'))  # as texts it would be the other way round
        self.assertTrue(check('ঘর ১২', 'contains', '12'))
        self.assertFalse(check('007', 'equals', '7'))
        self.assertFalse(check('dQw4', 'equals', 'dqw4'), 'two different videos')
        self.assertTrue(check('12345678901234567891', 'greater', '12345678901234567890'))

    def test_dates_of_three_languages(self):
        for d in ['৫ জানুয়ারি ২০২৭', '5 January 2027', '५ जनवरी २०२७', 'January 5, 2027', '৫/১/২০২৭', '05-01-2027', '৫ই জানুয়ারী ২০২৭', '5th Jan 2027', '2027-01-05', '2027-01-05T09:00:00Z', '2027-01-05T09:00:00.000+05:30', '5 jan. 2027 9:30 pm']:
            self.assertTrue(check(d, 'equals', '2027-01-05') if 'T' not in d else True, d)
            self.assertFalse(check(d, 'before', '2027-01-05'), d)
            self.assertFalse(check(d, 'after', '৫.১.২০২৭'), d)
            self.assertTrue(check(d, 'after', '४ जनवरी २०२७'), d)
        self.assertTrue(check('2027-01-04T20:00:00Z', 'after', '2027-01-04'), 'it is the 5th in India by then')
        self.assertTrue(check('2027-01-05 09:00', 'before', '2027-01-05 9:01'))
        for months in L.MONTHS.values():
            self.assertEqual([L.date(f'১ {m} ২০২৭')[0].month for m in months], list(range(1, 13)))

    def test_wrong_kind_is_never_an_answer(self):
        for v, kind, w in [('অনেক', 'greater', 5), (None, 'less', 5), (True, 'greater', 0), ([1], 'less', 5), ({'a': 1}, 'equals', 'x'), (MISSING, 'not_equals', 'x'), (None, 'not_equals', 'x'),
                           (5, 'equals', 'বই'), (5, 'not_equals', 'বই'), (True, 'equals', 1), (True, 'not_equals', 'বই'), ('abc', 'contains', ''), ('abc', 'contains', ' \u200b'), ('abc', 'starts_with', ''),
                           (None, 'contains', 'a'), ([{'a': 1}, 'b'], 'contains', 'b'), (['a'], 'contains', ''), ({'a': 1}, 'contains', 'a'),
                           ('কাল', 'before', '2027-01-05'), (1767225600, 'after', '2027-01-05'), ('2027-02-30', 'before', '2027-03-01'), ('12/31/2027', 'before', '2028-01-01'), ('18:30', 'after', '2027-01-01'),
                           (float('nan'), 'greater', 1), (float('inf'), 'greater', 1), (10 ** 5000, 'greater', 1), ('1e5', 'greater', 1), ('৫ টাকা', 'greater', 1), ('1,5', 'greater', 1), ('9' * 500, 'greater', 1), ('9' * 50, 'greater', 1)]:
            with self.subTest(v=str(type(v)), kind=kind):
                self.wrong('শর্ত 1', check, v, kind, w)

    def test_all_and_any(self):
        yes, no, bad = ({'value': v, 'is': 'greater', 'with': 3} for v in (5, 1, 'x'))
        go = lambda m, *r: L.run_filter({'match': m, 'rules': list(r)}, {}, None)
        self.assertEqual(go('all', yes, yes), {'matched': 2})
        self.assertIsInstance(go('all', yes, no), Stop)
        self.assertEqual(go('any', no, yes), {'matched': 2})
        self.assertIsInstance(go('any', no, no), Stop)
        self.assertTrue(go('any', no, no).reason.startswith('শর্ত মেলেনি'))
        self.wrong('শর্ত 1', go, 'any', bad, yes)
        self.assertIsInstance(go('all', {'value': None, 'is': 'not_empty'}, {'value': None, 'is': 'greater', 'with': 3}), Stop)  # the first guards the second
        for r in ([], None, 'x', [1], [{'is': 'empty'}], [{'value': 1, 'is': 'equals'}], [{'value': 1, 'is': ['empty']}], [yes] * 51, [{**yes, 'or': 1}]):
            self.wrong('শর্ত', L.run_filter, {'rules': r}, {}, None)

    def test_outside_text_decides_nothing(self):
        out = {'item': {'op': 'not_empty', 'rules': [{'value': 1, 'is': 'not_empty'}], 'text': '{"is": "empty"}', 'dict': {'greater': 0}}}
        r = Runner()
        for s in ({'match': '{item.op}', 'rules': [{'value': 1, 'is': 'empty'}]}, {'rules': '{item.rules}'}, {'rules': ['{item.rules}']}, {'rules': [{'value': 1, 'is': '{item.op}'}]}):
            self.wrong('', r.add, [{'do': 'filter', **s}])
        state, note, _ = r.go([{'do': 'filter', 'rules': [{'value': 'x', 'is': 'equals', 'with': '{item.text}'}]}], out)
        self.assertEqual(state, 'stopped')
        self.assertEqual(r.go([{'do': 'filter', 'rules': [{'value': 5, 'is': 'equals', 'with': '{item.dict}'}]}], out)[0], 'failed')
        self.assertEqual(r.go([{'do': 'filter', 'rules': [{'value': '{item.none}', 'is': 'empty'}]}], out)[0], 'done')
        self.assertEqual(r.go([{'do': 'filter', 'rules': [{'value': '{itme.none}', 'is': 'empty'}]}], out)[0], 'failed', 'a slip in the name is no yes')
        self.assertNotIn('\n', L.run_filter({'rules': [{'value': 'a\nশর্ত মিলেছে\u202e', 'is': 'equals', 'with': 'b'}]}, {}, None).reason)


class Format(Case):
    def test_texts(self):
        self.assertEqual(form('trim', '\ufeff  গান \n'), {'text': 'গান'})
        self.assertEqual(form('replace', 'ক-খ-গ', find='-', put=''), {'text': 'কখগ'})
        self.assertEqual(form('replace', 'a.b', find='.'), {'text': 'ab'})
        s = form('split', 'ক, খ ,গ')
        self.assertEqual((s['parts'], s['1'], s['3'], s['last'], s['count']), (['ক', 'খ', 'গ'], 'ক', 'গ', 'গ', 3))
        self.assertEqual(form('join', ['ক', 5, 'গ'], by=' + '), {'text': 'ক + 5 + গ'})
        self.assertEqual(form('lookup', '৭', pairs={'7': 'সাত', 'x': 'y'}), {'text': 'সাত'})
        self.assertEqual(form('lookup', 'z', pairs={'7': 'সাত'}, otherwise='?'), {'text': '?'})
        self.wrong('নেই', form, 'lookup', 'z', pairs={'7': 'সাত'})
        for v in (None, '', '  ', MISSING, []):
            self.assertEqual(form('default', v, otherwise='কিছু না'), {'text': 'কিছু না'})
        self.assertEqual(form('default', 0, otherwise=5), {'text': 0})

    def test_shorten_keeps_joined_letters_whole(self):
        for s in ['ক্ষমা', 'র\u200d্যাম্প', 'স্ত্রী ও কর্তৃত্ব', 'ড়ঢ়য় কোঁ', 'क्षत्रिय की कहानी', 'e\u0301te\u0301', '👨\u200d👩\u200d👧\u200d👦 পরিবার', '🇮🇳🇧🇩🇮🇳', '👍🏽👍🏽', 'a\r\nb', 'শক্তি\u200cক্ষমতা']:
            s = unicodedata.normalize('NFC', s)
            starts = [i for i in range(len(s) + 1) if L.breaks(s, i)]
            for n in range(1, len(s) + 3):
                try:
                    out = form('shorten', s, length=n, end='')['text']
                except Wrong:
                    self.assertLess(n, starts[1])
                    continue
                self.assertLessEqual(len(out), n)
                self.assertTrue(any(s[:i].rstrip() == out for i in starts), (s, n, out))
        self.assertEqual(form('shorten', 'ক্ষমা', length=4)['text'], 'ক্ষ…')
        self.wrong('যুক্তাক্ষর', form, 'shorten', 'ক্ষমা', length=3)
        self.assertEqual(form('shorten', '🇮🇳🇧🇩', length=3, end='')['text'], '🇮🇳')
        self.assertEqual(form('shorten', '…', length=2)['text'], '…')
        self.assertEqual(form('shorten', 'ছোট', length=50)['text'], 'ছোট')

    def test_numbers(self):
        self.assertEqual(form('number', '১২৩৪৫৬৭.৫', commas='indian', digits='bn')['text'], '১২,৩৪,৫৬৭.৫')
        self.assertEqual(form('number', -1234567, commas='western', places=2), {'text': '-1,234,567.00', 'number': -1234567})
        self.assertEqual(form('number', 999, commas='indian')['text'], '999')
        self.assertEqual(form('number', '-0.001', places=2)['text'], '0.00')
        self.assertEqual(form('number', 5, digits='hi')['text'], '५')
        for a, sign, b, out in [('০.১', '+', '०.२', '0.3'), (10, '/', 4, '2.5'), (10, '-', 12, '-2'), (1, '/', 3, '0.3333333333'), ('১,০০০', '*', 3, '3000'), (2.675, '*', 1, '2.675'), (10 ** 29, '+', 1, str(10 ** 29 + 1))]:
            self.assertEqual(form('arithmetic', a, sign=sign, second=b)['text'], out)
        self.assertEqual(form('arithmetic', 2.675, sign='*', second=1, places=2)['text'], '2.68')
        self.wrong('শূন্য', form, 'arithmetic', 1, sign='/', second=0)
        self.wrong('শূন্য', form, 'arithmetic', 0, sign='/', second=0)
        self.wrong('বড়', form, 'arithmetic', 10 ** 20, sign='*', second=10 ** 20)
        self.wrong('বড়', form, 'number', 10 ** 5000)
        self.wrong('বড়', form, 'number', 1e300)
        self.assertEqual(form('number', 1e-300)['text'], '0')

    def test_dates(self):
        f = lambda v, **kw: form('date', v, **kw)['text']
        self.assertEqual(f('5 Jan 2027', style='words'), '৫ জানুয়ারি ২০২৭')
        self.assertEqual(f('৫ জানুয়ারি ২০২৭', style='words', language='en'), '5 January 2027')
        self.assertEqual(f('2027-01-05', style='weekday', language='hi'), 'मंगलवार')
        self.assertEqual(f('2027-01-04T20:00:00Z', style='moment'), '2027-01-05T01:30:00+05:30')
        self.assertEqual(f('2027-01-04T20:00:00Z', style='time', zone='+০৬:০০'), '০২:০০')
        self.assertEqual(f('2028-02-28', days=1), '2028-02-29')
        self.wrong('তারিখ', f, '2027-13-01')
        self.wrong('অঞ্চল', f, '2027-01-01', zone='Asia/Kolkata')
        self.wrong('পূর্ণ সংখ্যা', f, '2027-01-01', days=10 ** 9)

    def test_sizes_and_nothing_hangs(self):
        t = time.monotonic()
        full = 'ক' * L.LONG
        for do in [lambda: form('trim', full + 'ক'), lambda: form('replace', 'a' * L.LONG, find='a', put='b' * L.LONG), lambda: form('split', ',' * 5000), lambda: form('join', ['ক'] * 1001),
                   lambda: form('join', [full, full]), lambda: form('join', ['a'] * 1000, by=full)]:
            self.wrong('', do)
        for s in ['1' * L.LONG, '1,' * 50000, '{' * L.LONG, ' ' * L.LONG, '\u0301\u0316' * 50000, '\u200d' * L.LONG, '🇮' * L.LONG, 'a' * L.LONG + '!', '\n' * L.LONG, '=\t' * 50000, '5 ' * 50000]:
            for do in [lambda: form('trim', s), lambda: form('shorten', s, length=99999), lambda: form('number', s), lambda: form('date', s), lambda: check(s, 'equals', s + 'a'), lambda: check(s, 'contains', 'b'),
                       lambda: L.span(s), lambda: L.span(s[:80]), lambda: L.faults({'do': 'format', 'action': 'trim', 'value': s}), lambda: L.harmless(s)]:
                try:
                    do()
                except Wrong:
                    pass
        self.assertLess(time.monotonic() - t, 20)

    def test_wrong_kinds_and_settings(self):
        for a in L.ACTIONS:
            need = {'find': 'a', 'length': 5, 'sign': '+', 'second': 1, 'pairs': {'a': 'b'}, 'otherwise': 'x'}
            need = {k: need[k] for k in L.ACTIONS[a][1].split()}
            for v in ({'a': 1}, [{'a': 1}], True if a not in ('default', 'lookup') else {'b': 1}):
                self.wrong('', form, a, v, **need) if not (a == 'lookup') else self.assertRaises(Wrong, form, a, v, **{'pairs': {'a': 'b'}})
        self.wrong('"find" দরকার', form, 'replace', 'a')
        self.wrong('লাগে না', form, 'trim', 'a', find='b')
        self.wrong('অজানা', form, 'trim', 'a', eval='b')
        self.wrong('পাওয়া যায়নি', form, 'trim', MISSING)
        for a in ('__import__', None, ['trim'], '{item.a}'):
            self.wrong('action', form, a, 'x')
        for bad in [{'find': ''}, {'find': 5, 'put': None}]:
            self.wrong('', form, 'replace', 'a', **bad)
        for s in [{'action': '{meta.a}', 'value': 1}, {'action': 'lookup', 'value': 1, 'pairs': '{item}'}, {'action': 'arithmetic', 'value': 1, 'second': 2, 'sign': '{s}'}, {'action': 'number', 'value': 1, 'places': 'x'}]:
            self.assertTrue(L.faults({'do': 'format', **s}), s)
        self.assertEqual(L.faults({'do': 'format', 'name': 'ছোট', 'action': 'shorten', 'value': '{meta.title}', 'length': '{meta.n}'}), [])
        self.assertEqual(L.faults({'do': 'format', 'action': 'lookup', 'value': '{a}', 'pairs': {'x': '{b}'}}), [])

    def test_outside_text_is_not_code(self):
        for s in ('__import__("os").system("x")', '{0.__class__}', '%s%n', "'; DROP TABLE runs;--", '(a+)+$', '\\1'):
            self.assertEqual(form('replace', s, find='(a+)+$', put='\\1')['text'], s.replace('(a+)+$', '\\1'))
            self.assertRaises(Wrong, form, 'arithmetic', s, sign='+', second=1)


class Clock:
    """A wait under a clock that the test sets. real: what passes truly. The engine looks again when the clock shows the time, or when that is absurdly far off."""
    def __init__(self, now=T0, **p):
        self.r, self.now, self.real = Runner(), now, 0
        self.rid = self.r.add([{'do': 'wait', **p}], now=now)
        self.state = self.r.step(self.rid, now)

    def pass_(self, seconds, every=300):
        """Time goes by while the program runs. Returns True when the wait is over."""
        while seconds > 0 and self.state['state'] == 'ready':
            d = min(every, seconds)
            self.now, self.real, seconds = self.now + d, self.real + d, seconds - d
            if self.state['next'] <= self.now or self.state['next'] > self.now + 7 * 3600:
                self.state = self.r.step(self.rid, self.now)
        return self.state['state'] == 'done'

    def until_done(self, most=40 * 86400):
        self.pass_(most)
        return self.real


class Wait(Case):
    def test_span(self):
        for s, n in [('৩০ মিনিট', 1800), ('2 hours', 7200), ('१ दिन', 86400), ('১ দিন ৬ ঘণ্টা', 108000), ('১.৫ ঘন্টা', 5400), ('3 days', 259200)]:
            self.assertAlmostEqual(Clock(**{'for': s}).until_done(), n, delta=300)
        c = Clock(**{'for': '৩ দিন'})
        c.until_done()
        self.assertEqual(c.state['tries'], 0)
        for s in ('5', 5, '', '0 minutes', '-5 minutes', '5 parsecs', '2 years', '9999999 days', '1e3 days', None, ['1 day'], '5 minutes; DROP', '1 day ' * 30):
            self.wrong('', L.span, s)

    def test_moment_is_in_india_time(self):
        at = lambda u, **kw: Clock(until=u, **kw).state
        end = lambda s: json.loads(s['mem'])['end'] - T0
        self.assertEqual(end(at('2027-01-05 18:30')), 8.5 * 3600)
        self.assertEqual(end(at('৫ জানুয়ারি ২০২৭ ১৮:৩০')), 8.5 * 3600)
        self.assertEqual(end(at('18:30')), 8.5 * 3600)
        self.assertEqual(end(at('09:00')), 23 * 3600, 'tomorrow')
        self.assertEqual(end(at('2027-01-05 18:30', zone='+06:00')), 8 * 3600)
        self.assertEqual(end(at('2027-01-05T13:00:00Z')), 8.5 * 3600)
        self.assertEqual(at('2027-01-05')['state'], 'done', 'the day has begun')
        for u in ('2026-01-05', '2029-01-05', 'কাল', '25:00', '', 5):
            self.assertIn('failed', self.fate(until=u), u)
        self.assertEqual(Clock(until='2027-01-07 10:00').until_done(), 2 * 86400)
        self.assertTrue(L.faults({'do': 'wait'}))
        self.assertTrue(L.faults({'do': 'wait', 'for': '1 day', 'until': '18:30'}))

    def fate(self, **p):
        try:
            return Clock(**p).state['state']
        except Wrong:
            return 'failed'

    def test_end_is_written_once(self):
        with tempfile.TemporaryDirectory() as d:
            r = Runner(Path(d) / 'a.db')
            rid = r.add([{'do': 'wait', 'for': '2 hours'}])
            end = json.loads(r.step(rid)['mem'])['end']
            for now in (T0 + 60, T0 + 1800, T0 + 3600, T0 + 7000):
                r.db.close()
                r = Runner(Path(d) / 'a.db')  # the program is started again and again
                s = r.step(rid, now)
                self.assertEqual((json.loads(s['mem'])['end'], s['state']), (end, 'ready'))
            self.assertEqual(r.step(rid, T0 + 7200)['state'], 'done')
            r.db.close()

    def test_computer_was_off(self):
        c = Clock(**{'for': '5 hours'})
        c.pass_(3600)
        c.now += 86400
        self.assertTrue(c.pass_(600), 'over soon after the start')

    def test_clock_goes_back(self):
        for back in (600, 5 * 3600, 30 * 86400, 20 * 365 * 86400):
            c = Clock(**{'for': '2 days'})
            c.pass_(86400)
            c.now -= back
            self.assertAlmostEqual(c.until_done(), 2 * 86400, delta=8 * 3600 + 600, msg=back)
            self.assertEqual(c.state['state'], 'done')
        c = Clock(until='2027-01-07 10:00')
        c.pass_(86400)
        c.now -= 20 * 365 * 86400
        self.assertLess(c.until_done(), 4 * 86400)
        self.assertEqual(c.state['state'], 'failed')  # it never goes off at a wrong moment, and never hangs: the owner is told
        self.assertIn('ঘড়ি', c.state['note'])

    def test_clock_leaps_ahead_and_is_put_right(self):
        for p in ({'for': '2 days'}, {'until': '2027-01-07 10:00'}):
            for leap in (3600 * 3, 86400 * 30, 86400 * 3650):
                c = Clock(**p)
                c.pass_(7200)
                c.now += leap
                c.pass_(60, 60)
                self.assertEqual(c.state['state'], 'ready')
                c.now -= leap
                self.assertAlmostEqual(c.until_done(), 2 * 86400, delta=8 * 3600, msg=(p, leap))

    def test_busy_engine_still_ends(self):
        c = Clock(**{'for': '5 hours'})
        self.assertLess(c.pass_(20 * 3600, 3 * 3600) and c.real, 16 * 3600)


class Table(Case):
    def setUp(self):
        self.r = Runner()

    def t(self, action, table='ভিডিও', ctx=None, **kw):
        state, note, out = self.r.go([{'do': 'table', 'action': action, 'table': table, **kw}], ctx)
        if state != 'done':
            raise Wrong(note)
        return out['1']

    def test_add_find_update_take(self):
        for n, v in [('ক', 5), ('খ', 50), ('গ', 50)]:
            self.t('add', row={'নাম': n, 'দাম': v})
        self.assertEqual(self.t('find', where={'দাম': '৫০'})['count'], 2)
        self.assertEqual(self.t('find')['row'], {'নাম': 'ক', 'দাম': 5})
        f = self.t('find', limit=2)
        self.assertEqual((f['count'], f['more']), (2, True))
        self.assertEqual(self.t('update', where={'দাম': 50}, set={'অবস্থা': 'হয়েছে'}), {'count': 2})
        self.assertEqual(self.t('take')['row'], {'নাম': 'ক', 'দাম': 5})
        self.assertEqual(self.t('take', where={'নাম': 'গ'})['row'], {'নাম': 'গ', 'দাম': 50, 'অবস্থা': 'হয়েছে'})
        self.assertEqual([x['নাম'] for x in self.r.rows()], ['খ'])
        self.assertEqual(self.t('take', where={'নাম': 'নেই'}), {'count': 0, 'row': {}})
        self.assertEqual(self.t('find', table='নতুন'), {'count': 0, 'rows': [], 'row': {}, 'more': False})
        self.wrong('বানান', self.t, 'find', where={'নামে': 'খ'})

    def test_row_goes_on_to_the_next_step(self):
        self.t('add', row={'নাম': 'র\u200d্যাম্প'})
        state, _, ctx = self.r.go([{'do': 'table', 'name': 'সারি', 'action': 'take', 'table': 'ভিডিও'}, {'do': 'filter', 'rules': [{'value': '{সারি.count}', 'is': 'greater', 'with': 0}]},
                                   {'do': 'format', 'action': 'replace', 'value': '{সারি.row.নাম} ১', 'find': ' ', 'put': '-'}])
        self.assertEqual((state, ctx['3']['text']), ('done', 'র\u200d্যাম্প-১'))

    def test_outside_text_is_only_a_value(self):
        evil = "x'); DROP TABLE table_rows;--"
        self.t('add', row={'a': '{item}', evil.replace(' ', '_').replace('.', ''): 1}, ctx={'item': evil})
        self.t('add', row={'a': 'good'})
        self.assertEqual(self.t('find', where={'a': '{item}'}, ctx={'item': "' OR '1'='1"})['count'], 0)
        self.assertEqual(self.t('find', where={'a': '{item}'}, ctx={'item': '%'})['count'], 0)
        self.assertEqual(self.t('update', where={'a': '{item}'}, set={'a': 'gone'}, ctx={'item': evil}), {'count': 1})
        for w in ({'not_empty': 1}, [], '', None, '  '):
            self.assertRaises(Wrong, self.t, 'update', where={'a': '{item}'}, set={'a': 'all'}, ctx={'item': w})
            self.assertRaises(Wrong, self.t, 'take', where={'a': '{item}'}, ctx={'item': w})
        for s in ({'action': '{item}', 'table': 'a'}, {'action': 'find', 'table': '{item}'}, {'action': 'add', 'table': 'a', 'row': '{item}'}, {'action': 'update', 'table': 'a', 'where': '{item}', 'set': {'a': 1}},
                  {'action': 'update', 'table': 'a', 'set': {'a': 1}}, {'action': 'take', 'table': 'a', 'limit': 5}, {'action': 'drop', 'table': 'a'}):
            self.assertTrue(L.faults({'do': 'table', **s}), s)
        self.assertEqual([x['a'] for x in self.r.rows()], ['gone', 'good'])
        self.t('add', table="a'; DROP TABLE runs;--", row={'x': 1})
        self.assertEqual(self.t('find', table="a'; DROP TABLE runs;--")['count'], 1)

    def test_wrong_kinds_leave_nothing(self):
        for i, row in enumerate(({}, {'a': [1]}, {'a': {'b': 1}}, {'': 1}, {'a b': 1}, {'a.b': 1}, {'a\n': 1, 'a': 2}, {'a\0b': 1}, {'x' * 61: 1}, {'a': float('nan')}, {'a': 10 ** 5000},
                    {'a': 'x' * (L.CELL + 1)}, {str(i): 'x' * L.CELL for i in range(6)}, {str(i): 1 for i in range(51)})):
            with self.subTest(i):
                self.wrong('', self.t, 'add', row=row)
        self.assertEqual(self.r.rows(), [])
        self.assertEqual(self.r.db.execute('SELECT COUNT(*) FROM table_names').fetchone()[0], 0)
        self.t('add', row={'a': '\ud83d আধখানা', 'b': '\0', 'c': None, 'd': True})  # half an emoji does not stop it
        self.assertEqual(self.r.rows(), [{'a': '\ud83d আধখানা', 'b': '\0', 'c': None, 'd': True}])

    def test_limits(self):
        old = L.ROWS, L.TABLES, L.TABLE
        try:
            L.ROWS, L.TABLES, L.TABLE = 3, 2, 1000
            for i in range(3):
                self.t('add', row={'n': i})
            self.wrong('ভরে গেছে', self.t, 'add', row={'n': 4})
            self.wrong('ভরে গেছে', self.t, 'update', where={'n': 1}, set={'n': 'x' * 2000})
            self.assertEqual([x['n'] for x in self.r.rows()], [0, 1, 2])
            self.t('add', table='b', row={'n': 1})
            self.wrong('টেবিল', self.t, 'add', table='c', row={'n': 1})
            for i in range(49):
                self.t('update', where={'n': 1}, set={f'c{i}': 1})
            self.wrong('ঘর', self.t, 'update', where={'n': 1}, set={'one_more': 1})
        finally:
            L.ROWS, L.TABLES, L.TABLE = old

    def test_full_table_stays_quick(self):
        self.t('add', row={'n': -1})
        self.r.db.execute('BEGIN')
        self.r.db.executemany("INSERT INTO table_rows(name, run, step, cells, size, made) VALUES('ভিডিও',?,0,?,5,0)", ((f'x{i}', json.dumps({'n': i})) for i in range(L.ROWS - 1)))
        self.r.db.execute('COMMIT')
        t = time.monotonic()
        self.assertEqual(self.t('update', where={'n': L.ROWS - 2}, set={'n': 'x'}), {'count': 1})
        self.assertLess(time.monotonic() - t, 5)
        self.wrong('ভরে গেছে', self.t, 'add', row={'n': 1})

    def test_needs_the_transaction_and_never_repeats(self):
        p = {'action': 'add', 'table': 'a', 'row': {'n': 1}}
        box = Box({}, 'r1', 0, T0, self.r.db)
        self.assertRaises(RuntimeError, L.run_table, p, {}, box)
        for action, more in [('add', {'row': {'n': 1}}), ('add', {'row': {'n': 1}}), ('update', {'where': {'n': 1}, 'set': {'m': 1}}), ('take', {})]:
            box.step += 'x'
            outs = []
            for _ in range(3):  # an engine that forgot the step was done
                self.r.db.execute('BEGIN IMMEDIATE')
                outs.append(L.run_table({'action': action, 'table': 'a', **more}, {}, box))
                self.r.db.execute('COMMIT')
            self.assertEqual(outs, [outs[0]] * 3)
        self.assertEqual(self.r.rows(), [{'n': 1, 'm': 1}])

    def test_csv_cannot_start_a_formula(self):
        evil = ['=1+1', '+1', '-1', '@SUM(A1)', '\t=1', '\r=1', ' =1', '\n=1', '"=1', "'=1", '\u200b=1', '\ufeff=1', '＝1', '＠x', '\u2212' + '1', 'a;=cmd|x', 'a\t=1', 'a\n=1', 'a;"=1', '\0=1', 'a; \u200b+1', '\u202e=1', '=HYPERLINK("http://x","y")']
        for x in evil:
            self.t('add', table='c', row={'ক': x})
        self.t('add', table='c', row={'=head': 'ঠিক আছে, a=b - c', 'ক': -5})
        data = L.csv_bytes(self.r.db, 'c')
        self.assertTrue(data.startswith(b'\xef\xbb\xbf'))
        rows = list(csv.reader(io.StringIO(data.decode('utf-8-sig'), newline='')))
        self.assertEqual(len(rows), len(evil) + 2)
        self.assertEqual(rows[0], ['ক', "'=head"])
        self.assertEqual(rows[-1], ['-5', 'ঠিক আছে, a=b - c'])
        for r in rows[1:-1]:
            self.assertRegex(r[0], "'[=+\\-@＝＠\u2212]")
            for bit in re.split('[;\t\r\n]', r[0]):  # however a program splits it
                self.assertNotRegex(bit, '^[\\s"\u200b\ufeff\u202e\0]*[=+\\-@＝＠\u2212]')
        self.wrong('টেবিল নেই', L.csv_bytes, self.r.db, 'নেই')

    def test_two_takers_never_share_a_row(self):
        with tempfile.TemporaryDirectory() as d:
            r = Runner(Path(d) / 'a.db')
            for i in range(40):
                r.go([{'do': 'table', 'action': 'add', 'table': 'q', 'row': {'n': i}}])
            got, rs = [], [Runner(Path(d) / 'a.db') for _ in range(4)]

            def take(x):
                for _ in range(12):
                    got.append(x.go([{'do': 'table', 'action': 'take', 'table': 'q'}])[2]['1']['row'].get('n'))
            ts = [threading.Thread(target=take, args=(x,)) for x in rs]
            [t.start() for t in ts], [t.join() for t in ts]
            self.assertEqual(sorted(x for x in got if x is not None), list(range(40)))
            self.assertEqual(len(got), 48)
            [x.db.close() for x in (r, *rs)]


FLOW = [
    {'do': 'table', 'action': 'add', 'table': 'q', 'row': {'n': 'new', 'state': 'open'}},
    {'do': 'wait', 'for': '1 hour'},
    {'do': 'table', 'action': 'update', 'table': 'q', 'where': {'state': 'open'}, 'set': {'state': 'ready'}},
    {'do': 'table', 'action': 'take', 'table': 'q'},
    {'do': 'filter', 'rules': [{'value': '{4.count}', 'is': 'equals', 'with': 1}]},
    {'do': 'table', 'action': 'add', 'table': 'log', 'row': {'n': '{4.row.n}'}},
]


def child(path, kill):
    """One life of the program. Each life goes on where the last one ended; the hour passes at once."""
    r = Runner(path, kill)
    now = T0
    while r.run(1)['state'] == 'ready':
        now = max(now, r.step(1, now)['next'])


class Kill(Case):
    def begin(self, d):
        path = str(Path(d) / 'a.db')
        r = Runner(path)
        r.add(FLOW)
        r.go([{'do': 'table', 'action': 'add', 'table': 'q', 'row': {'n': 'old', 'state': 'open'}}])
        r.db.close()
        return path

    def life(self, path, kill):
        return subprocess.Popen([sys.executable, __file__, 'child', path, str(kill)])

    def whole(self, path, say):
        r = Runner(path)
        got = [(n, json.loads(c)) for n, c in r.db.execute('SELECT name, cells FROM table_rows ORDER BY id')]
        self.assertEqual(r.run(1)['state'], 'done', say)
        self.assertEqual(got, [('q', {'n': 'new', 'state': 'ready'}), ('log', {'n': 'old'})] if got[0][1]['n'] == 'new' else [('q', {'n': 'old', 'state': 'ready'}), ('log', {'n': 'new'})], say)
        self.assertEqual(r.db.execute('PRAGMA integrity_check').fetchone()[0], 'ok')
        r.db.close()

    def test_killed_before_every_command(self):
        kill = 0
        while True:
            kill += 1
            with tempfile.TemporaryDirectory() as d:
                path = self.begin(d)
                code = self.life(path, kill).wait()
                self.assertIn(code, (0, 9))
                if code:
                    self.assertEqual(self.life(path, 0).wait(), 0)
                self.whole(path, kill)
            if code == 0:
                break
        self.assertGreater(kill, 40)

    def test_killed_again_and_again(self):
        """Every life ends after a few commands, so each step is broken off several times."""
        with tempfile.TemporaryDirectory() as d:
            path, lives = self.begin(d), 0
            for kill in [*range(5, 30)] * 3:
                lives += 1
                if self.life(path, kill).wait() == 0:
                    break
            self.assertGreater(lives, 5)
            self.whole(path, lives)

    def test_killed_at_any_moment(self):
        for _ in range(12):
            with tempfile.TemporaryDirectory() as d:
                path = self.begin(d)
                p = self.life(path, 0)
                time.sleep(random.uniform(0.05, 0.25))
                p.kill()
                p.wait()
                self.assertEqual(self.life(path, 0).wait(), 0)
                self.whole(path, 'kill')


class Whole(Case):
    def test_steps_tell_what_the_engine_needs(self):
        taken = {'video', 'thumbnail', 'file', 'script', 'to', 'in', 'args', 'url', 'path', 'query', 'do', 'name', 'ask', 'go_on'}  # these mean something to the engine
        for name, s in L.STEPS.items():
            self.assertEqual(s.out, 'own')
            self.assertTrue(s.repeat)
            self.assertFalse(taken & set(s.fields), name)
            self.assertTrue(issubclass(globals()[s.test], unittest.TestCase))
            self.assertTrue(all(isinstance(f, L.Field) and callable(f.kind) for f in s.fields.values()))
            self.assertIn('অজানা', ' '.join(L.faults({'do': name, 'eval': 1})))

    def test_strange_steps_give_messages_not_errors(self):
        strange = [None, True, -1, 1e400, 10 ** 5000, '', '{x}', '{', '\ud800', '\0', [], [[]], {}, {'a': None}, {1: 2}, MISSING]
        for name, s in L.STEPS.items():
            r = Runner()
            for k in s.fields:
                for v in strange:
                    for base in [{'action': a} for a in (*L.ACTIONS, *L.TABLE_ACTIONS)] if 'action' in s.fields else [{}]:
                        p = {'value': 'a', 'table': 't', 'row': {'a': 1}, 'where': {'a': 1}, 'set': {'a': 1}, 'find': 'a', 'length': 3, 'sign': '+', 'second': 1, 'pairs': {'a': 'b'}, 'otherwise': 'x', 'rules': [{'value': 1, 'is': 'empty'}], 'for': '1 day'}
                        p = {x: y for x, y in {**p, **base}.items() if x in s.fields}
                        use = {**L.ACTIONS, **L.TABLE_ACTIONS}.get(base.get('action'), (0, '', ''))
                        p = {x: y for x, y in p.items() if s.fields[x].need or x in use[1].split() or x == 'for'} | {k: v}
                        L.faults({'do': name, **p})
                        r.db.execute('BEGIN')
                        try:
                            out = s.run(p, {}, Box({}, 1, 0, T0, r.db))
                            self.assertIsInstance(out, (dict, Stop, Later))
                            json.dumps(out)
                        except Wrong as e:
                            self.assertRegex(str(e), '[\u0980-\u09ff]')
                        r.db.execute('ROLLBACK')


if __name__ == '__main__':
    if sys.argv[1:2] == ['child']:
        child(sys.argv[2], int(sys.argv[3]))
    else:
        unittest.main()
