// YouTube, Facebook and Instagram, each cut off at every single request.
'use strict';
const assert = require('assert'), vm = require('vm'), {test} = require('node:test'), {world, film, isLast, once, sum, CODE, MB, ME, OTHER, KEY} = require('./stand_in.js');

test('cut, lost or killed at every single request: one film in the end, whole and private', () => {
  const two = Buffer.alloc(1.25 * MB, 5), make = () => world({'a.mp4': two, 'a.json': {title: 'One', playlists: ['PL1234567890'], description: 'x'}, 'a.jpg': 'picture'}, MB);
  const plain = make();
  plain.press('yes');
  const from = plain.calls.length;
  plain.rounds(2);
  const many = plain.calls.length - from;
  assert(many > 12);
  for (const how of ['cut', 'lost', 'kill', {s: 503}]) for (let i = 1; i <= many; i++) {
    const W = make();
    W.press('yes');
    const base = W.calls.length;
    W.fail = (c, n) => n === base + i ? how : null;
    W.rounds(14);
    const v = W.videos[0];
    assert.deepEqual([W.videos.length, v.sum, v.privacy, v.thumb, W.lists.length, W.job().state], [1, sum(two), 'private', sum(Buffer.from('picture')), 1, 'done'], JSON.stringify(how) + ' at ' + i + ' ' + JSON.stringify(W.job()));
  }
});

