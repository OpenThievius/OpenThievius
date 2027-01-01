// SPDX-License-Identifier: AGPL-3.0-or-later
import assert from 'node:assert/strict';
import { test } from 'node:test';

import { type Action, familyOf, heldActions, repeatDelay } from './buttons.ts';
import { nearest } from './direction.ts';

const box = (left: number, top: number, width = 100, height = 40) => ({
  left,
  top,
  right: left + width,
  bottom: top + height
});

const controller = (
  pressed: number[],
  axes = [0, 0],
  mapping: GamepadMappingType = 'standard'
) => ({
  mapping,
  axes,
  buttons: Array.from({ length: 17 }, (_, index) => ({ pressed: pressed.includes(index) }))
});

const nothing = new Set<Action>();

void test('the control straight ahead wins over a nearer one to the side', () => {
  const candidates = [
    { item: 'aside', box: box(230, 180) },
    { item: 'below', box: box(100, 200) }
  ];

  assert.equal(nearest(box(100, 100), candidates, 'down'), 'below');
});

void test('a row in between is not skipped for a control in line further down', () => {
  const candidates = [
    { item: 'switch', box: box(400, 100, 40, 24) },
    { item: 'under', box: box(100, 180, 80, 24) }
  ];

  assert.equal(nearest(box(0, 0, 300, 24), candidates, 'down'), 'switch');
});

void test('each direction finds the control on its own side', () => {
  const candidates = [
    { item: 'up', box: box(200, 0) },
    { item: 'down', box: box(200, 200) },
    { item: 'left', box: box(0, 100) },
    { item: 'right', box: box(400, 100) }
  ];

  for (const direction of ['up', 'down', 'left', 'right'] as const)
    assert.equal(nearest(box(200, 100), candidates, direction), direction);
});

void test('nothing is found past the last control', () => {
  assert.equal(nearest(box(100, 100), [{ item: 'above', box: box(100, 0) }], 'down'), null);
});

void test('the buttons of a standard controller are read', () => {
  assert.deepEqual([...heldActions([controller([0, 15])], nothing)], ['accept', 'right']);
});

void test('a controller without the standard mapping is left out', () => {
  assert.equal(heldActions([null, controller([0], [0, 0], '')], nothing).size, 0);
});

void test('a stick pushed to a corner goes one way', () => {
  assert.deepEqual([...heldActions([controller([], [0.9, 0.7])], nothing)], ['right']);
});

void test('a stick on its way back still counts until it is well back', () => {
  const stick = [controller([], [0, 0.4])];

  assert.equal(heldActions(stick, nothing).size, 0);
  assert.deepEqual([...heldActions(stick, new Set(['down'] as const))], ['down']);
});

void test('a held direction speeds up to a limit', () => {
  assert.deepEqual([0, 1, 2, 100].map(repeatDelay), [350, 130, 120, 50]);
});

void test('a PlayStation controller is told by its name or its maker', () => {
  assert.equal(familyOf('DualSense Wireless Controller'), 'playstation');
  assert.equal(familyOf('054c-0ce6-Wireless Controller'), 'playstation');
  assert.equal(familyOf('Microsoft X-Box 360 pad 0'), 'xbox');
});
