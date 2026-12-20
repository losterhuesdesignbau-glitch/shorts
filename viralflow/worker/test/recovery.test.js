import { test } from 'node:test';
import assert from 'node:assert/strict';
import { scopedRecovery } from '../src/reels.js';

test('Tilt Room only enables Instagram and requires the pinned video digest', () => {
  const tilt={id:'ri-06165792b3c6d2ebfaea79f6edf6b7f0d52cfee1a67f18da854d046c0fb9956a',sha:'8ca7ac8d347eb864a4fcc091babb21023f9e0e3f3bd1a5d1c8e417baae51a453'};
  assert.equal(scopedRecovery(tilt,'instagram'),'iiX9iToEbus');
  assert.equal(scopedRecovery(tilt,'tiktok'),null);
  assert.equal(scopedRecovery(tilt,'youtube'),null);
  assert.equal(scopedRecovery({...tilt,sha:'wrong'},'instagram'),null);
  assert.equal(scopedRecovery({...tilt,id:'other'},'instagram'),null);
});

test('Tilt Room 3.4 retries only its exact Instagram delivery', () => {
  const r={id:'ri-030934b69376de7fc8361028e1bad8173dbdb5db49b7fb905680ced97a5ce26f',sha:'aa75532d0bf23f2f9b33b4637515775feb5864f559e2689e47a95a6c57254e90'};
  assert.equal(scopedRecovery(r,'instagram'),'0Sk5X4soHLo');
  assert.equal(scopedRecovery(r,'youtube'),null);
  assert.equal(scopedRecovery(r,'tiktok'),null);
  assert.equal(scopedRecovery({...r,sha:'wrong'},'instagram'),null);
});
