// SPDX-License-Identifier: GPL-3.0-or-later
// Which control is next in a direction. Adapted from OpenRAC's launcher/src/lib/pad.ts at
// b109a0c259d404d7e65803496fdfd312f73a6194 (THIRD_PARTY_NOTICES.md).

export type Direction = 'up' | 'down' | 'left' | 'right';

export interface Box {
  left: number;
  right: number;
  top: number;
  bottom: number;
}

/** A gap in the direction counts this many times what an offset to the side does. */
const GAP_WEIGHT = 13;

/** The box as seen when `direction` is down: the same sums then serve all four. */
function facing(box: Box, direction: Direction): Box {
  const { left, right, top, bottom } = box;

  switch (direction) {
    case 'down':
      return box;
    case 'up':
      return { left, right, top: -bottom, bottom: -top };
    case 'right':
      return { left: top, right: bottom, top: left, bottom: right };
    case 'left':
      return { left: top, right: bottom, top: -right, bottom: -left };
  }
}

const middle = (start: number, end: number) => (start + end) / 2;

/** More than a pixel further on, so that a button a fraction lower in the same row is not below. */
function isBelow(from: Box, to: Box): boolean {
  return to.top >= from.top + 1 && middle(to.top, to.bottom) > middle(from.top, from.bottom) + 1;
}

function gapBelow(from: Box, to: Box): number {
  return Math.max(0, to.top - from.bottom);
}

function distanceBelow(from: Box, to: Box): number {
  const aside = middle(to.left, to.right) - middle(from.left, from.right);

  return GAP_WEIGHT * gapBelow(from, to) ** 2 + aside ** 2;
}

function inLine(from: Box, to: Box): boolean {
  return to.left < from.right && to.right > from.left;
}

/** The control nearest `from` in `direction`, or null when there is none that way. */
export function nearest<Item>(
  from: Box,
  candidates: { item: Item; box: Box }[],
  direction: Direction
): Item | null {
  const start = facing(from, direction);
  const sideways = direction === 'left' || direction === 'right';
  const ahead = candidates
    .map(({ item, box }) => ({ item, box: facing(box, direction) }))
    .filter(({ box }) => isBelow(start, box));
  // In line comes first: always in a row, and up or down unless the other is in a row in between.
  const lineWins = (first: Box, second: Box) =>
    inLine(start, first) &&
    !inLine(start, second) &&
    (sideways || gapBelow(start, first) < second.bottom - start.bottom);
  let best: { item: Item; box: Box } | null = null;

  for (const candidate of ahead) {
    if (
      !best ||
      lineWins(candidate.box, best.box) ||
      (!lineWins(best.box, candidate.box) &&
        distanceBelow(start, candidate.box) < distanceBelow(start, best.box))
    )
      best = candidate;
  }

  return best?.item ?? null;
}
