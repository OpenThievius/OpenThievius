// SPDX-License-Identifier: GPL-3.0-or-later
// What a controller's buttons do in the launcher. Adapted from OpenRAC's launcher/src/lib/pad.ts at
// b109a0c259d404d7e65803496fdfd312f73a6194 (THIRD_PARTY_NOTICES.md).
import type { Direction } from './direction.ts';

export type Action = Direction | 'accept' | 'back' | 'previous-page' | 'next-page';

export type ControllerFamily = 'xbox' | 'playstation';

type ControllerState = Pick<Gamepad, 'mapping' | 'axes'> & {
  buttons: readonly Pick<GamepadButton, 'pressed'>[];
};

/** The places of the standard mapping (w3c.github.io/gamepad). */
const buttonActions: [number, Action][] = [
  [0, 'accept'],
  [1, 'back'],
  [4, 'previous-page'],
  [5, 'next-page'],
  [9, 'accept'],
  [12, 'up'],
  [13, 'down'],
  [14, 'left'],
  [15, 'right']
];

/** How far the stick is pushed before it counts, and how far back before it no longer does. */
const STICK_PRESSED = 0.5;
const STICK_RELEASED = 0.35;

const REPEAT_DELAY = 350;
const REPEAT_SLOWEST = 130;
const REPEAT_FASTEST = 50;
/** Each repeat comes this much sooner than the one before. */
const REPEAT_SPEED_UP = 10;

/** What is held down on any of the controllers. `before` is what was: a stick near the edge does not flicker. */
export function heldActions(
  controllers: readonly (ControllerState | null)[],
  before: ReadonlySet<Action>
): Set<Action> {
  const held = new Set<Action>();

  for (const controller of controllers) {
    if (controller?.mapping !== 'standard') continue;

    for (const [index, action] of buttonActions)
      if (controller.buttons[index]?.pressed) held.add(action);

    const [across = 0, down = 0] = controller.axes;
    const pushes: [Direction, number, number][] = [
      ['left', -across, Math.abs(down)],
      ['right', across, Math.abs(down)],
      ['up', -down, Math.abs(across)],
      ['down', down, Math.abs(across)]
    ];

    // Of a stick pushed to a corner, only the stronger half counts.
    for (const [direction, push, other] of pushes)
      if (push >= other && push >= (before.has(direction) ? STICK_RELEASED : STICK_PRESSED))
        held.add(direction);
  }

  return held;
}

/** How long a held direction waits before its next step: long once, then shorter and shorter. */
export function repeatDelay(repeats: number): number {
  if (repeats === 0) return REPEAT_DELAY;

  return Math.max(REPEAT_FASTEST, REPEAT_SLOWEST - REPEAT_SPEED_UP * (repeats - 1));
}

/** Which signs are on the buttons, from the name the browser gives the controller. */
export function familyOf(name: string): ControllerFamily {
  return /playstation|dualshock|dualsense|sony|054c/i.test(name) ? 'playstation' : 'xbox';
}
