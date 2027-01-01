// SPDX-License-Identifier: GPL-3.0-or-later
// The launcher without a mouse: a controller or the arrow keys move the focus to the nearest control, and the
// focus stays on something that can be pressed. It reads the document as it is and knows no page; the parts of
// the window are marked with data-region. Adapted from OpenRAC's launcher/src/lib/pad.ts at
// b109a0c259d404d7e65803496fdfd312f73a6194 (THIRD_PARTY_NOTICES.md).
import {
  type Action,
  type ControllerFamily,
  familyOf,
  heldActions,
  repeatDelay
} from './buttons.ts';
import { type Box, type Direction, nearest } from './direction.ts';

interface Options {
  /** What the back button does when no menu or dialog is open. */
  goBack: () => void;
  /** Whether the buttons are meant for something else, such as the game that runs. */
  isBusy: () => boolean;
}

/** Where the focus was last in a menu, a dialog or the page. */
interface Spot {
  element: HTMLElement;
  box: Box;
}

// Tabs and menu items are left out of the Tab key's order, but the controller goes to each of them.
const FOCUSABLE = 'button, select, [role="tab"], [role="menuitem"]';
const CURRENT = '[aria-current="page"]';

/** How often the controllers are looked at while the buttons are not for the launcher: a running game needs the time. */
const IDLE_INTERVAL = 250;
const MOUSE_MOVED = 2;

const arrowKeys: Partial<Record<string, Direction>> = {
  ArrowUp: 'up',
  ArrowDown: 'down',
  ArrowLeft: 'left',
  ArrowRight: 'right'
};

function isDirection(action: Action): action is Direction {
  return ['up', 'down', 'left', 'right'].includes(action);
}

/** Where the focus may go: the open menu, else the open dialog, else the whole page. */
function layer(): HTMLElement {
  return (
    document.querySelector<HTMLElement>('[role="menu"]') ??
    [...document.querySelectorAll<HTMLElement>('dialog[open]')].at(-1) ??
    document.body
  );
}

function isShown(element: HTMLElement): boolean {
  return element.isConnected && element.getClientRects().length > 0;
}

function isUsable(element: HTMLElement): boolean {
  return (
    isShown(element) && !element.matches(':disabled') && !element.closest('[data-controller-skip]')
  );
}

function usableIn(root: HTMLElement): HTMLElement[] {
  return [...root.querySelectorAll<HTMLElement>(FOCUSABLE)].filter(isUsable);
}

function focusedAmong(elements: HTMLElement[]): HTMLElement | undefined {
  return elements.find((element) => element === document.activeElement);
}

function regionOf(element: HTMLElement): HTMLElement | null {
  return element.closest<HTMLElement>('[data-region]');
}

/** The bar is above the rest and the list beside the page: each is left and entered that way only. */
function mayCross(from: HTMLElement, to: HTMLElement, direction: Direction): boolean {
  const regions = [regionOf(from), regionOf(to)];

  if (regions[0] === regions[1]) return true;
  const throughBar = regions.some((region) => region?.dataset.region === 'bar');

  return throughBar === (direction === 'up' || direction === 'down');
}

function centreDistance(first: Box, second: Box): number {
  return Math.hypot(
    first.left + first.right - second.left - second.right,
    first.top + first.bottom - second.top - second.bottom
  );
}

/** Goes `change` choices along, round from one end to the other. */
function stepChoice(select: HTMLSelectElement, change: number) {
  const count = select.options.length;

  select.selectedIndex = (select.selectedIndex + change + count) % count;
  select.dispatchEvent(new Event('change', { bubbles: true }));
}

/** Nothing is left to go to that way: what there is to read moves instead. */
function scrollFrom(element: HTMLElement, direction: Direction) {
  if (direction === 'left' || direction === 'right') return;
  let area = layer().querySelector<HTMLElement>('[data-controller-scroll]');

  for (let parent = element.parentElement; parent && !area; parent = parent.parentElement)
    if (parent.scrollHeight > parent.clientHeight && getComputedStyle(parent).overflowY === 'auto')
      area = parent;

  area?.scrollBy({ top: (direction === 'down' ? 0.4 : -0.4) * area.clientHeight });
}

class Controller {
  /** Whether the focus is moved by buttons or arrow keys, and not by a pointer. */
  inUse = $state(false);
  /** The signs on the controller in use, or null when it is the keyboard. */
  family = $state<ControllerFamily | null>(null);

  private options?: Options;
  private spots = new WeakMap<HTMLElement, Spot>();
  private held = new Set<Action>();
  private repeat: { action: Direction; count: number; at: number } | null = null;
  private polling = false;
  private settling = false;

  /** Starts listening. Returns what stops it. */
  start(options: Options): () => void {
    this.options = options;
    const listening = new AbortController();
    const { signal } = listening;
    const observer = new MutationObserver(() => this.settle());

    observer.observe(document.body, {
      childList: true,
      subtree: true,
      attributes: true,
      attributeFilter: ['disabled', 'open']
    });
    window.addEventListener('gamepadconnected', () => this.connect(signal), { signal });
    window.addEventListener('keydown', (event) => this.pressKey(event), { signal });
    window.addEventListener('pointerdown', () => this.leave(), { signal });
    window.addEventListener(
      'pointermove',
      // A page that scrolls under a mouse at rest also sends this.
      ({ movementX, movementY }) => {
        if (Math.hypot(movementX, movementY) > MOUSE_MOVED) this.leave();
      },
      { signal }
    );
    window.addEventListener('focusin', ({ target }) => this.remember(target), { signal });
    window.addEventListener('focusout', () => this.settle(), { signal });
    this.connect(signal);

    return () => {
      listening.abort();
      observer.disconnect();
    };
  }

  /** Shows the focus, and with `family` the signs of that controller's buttons. */
  use(family: ControllerFamily | null) {
    this.inUse = true;
    this.family = family;
    document.documentElement.dataset.input = 'controller';
    this.settle();
  }

  private leave() {
    this.inUse = false;
    this.family = null;
    delete document.documentElement.dataset.input;
  }

  private connect(signal: AbortSignal) {
    if (this.polling || !navigator.getGamepads().some(Boolean)) return;
    this.polling = true;
    // Browsers show a controller once a button is pressed. That press only brings up the focus if there was none to see.
    if (!this.inUse) this.held = heldActions(navigator.getGamepads(), this.held);
    this.use(this.connectedFamily());

    const look = () => {
      if (signal.aborted || !navigator.getGamepads().some(Boolean)) {
        this.polling = false;
        this.held.clear();
        this.repeat = null;

        return;
      }

      const listens = document.hasFocus() && !this.options?.isBusy();

      this.poll(performance.now(), listens);
      if (listens) requestAnimationFrame(look);
      else setTimeout(look, IDLE_INTERVAL);
    };

    requestAnimationFrame(look);
  }

  private connectedFamily(): ControllerFamily {
    return familyOf(navigator.getGamepads().find(Boolean)?.id ?? '');
  }

  private poll(now: number, listens: boolean) {
    const held = heldActions(navigator.getGamepads(), this.held);
    const pressed = [...held].filter((action) => !this.held.has(action));

    this.held = held;

    // A button still down when the game ends acts only once it is pressed again.
    if (!listens) {
      this.repeat = null;

      return;
    }

    if (this.repeat && !held.has(this.repeat.action)) this.repeat = null;

    for (const action of pressed) {
      if (this.family === null) this.use(this.connectedFamily());
      if (isDirection(action)) this.repeat = { action, count: 0, at: now + repeatDelay(0) };
      this.act(action);
    }

    if (this.repeat && now >= this.repeat.at) {
      this.repeat.count += 1;
      this.repeat.at = now + repeatDelay(this.repeat.count);
      this.move(this.repeat.action, true);
    }
  }

  private pressKey(event: KeyboardEvent) {
    if (event.defaultPrevented || event.altKey || event.ctrlKey || event.metaKey) return;
    const direction = arrowKeys[event.key];

    if (direction) {
      event.preventDefault();
      this.use(null);
      this.move(direction, event.repeat);
    } else if (event.key === 'Escape' && layer() === document.body) {
      this.options?.goBack();
    }
  }

  private act(action: Action) {
    if (isDirection(action)) this.move(action);
    else if (action === 'accept') this.accept();
    else if (action === 'back') this.back();
    else this.turnPage(action === 'next-page' ? 1 : -1);
  }

  private move(direction: Direction, repeated = false) {
    const root = layer();
    const elements = usableIn(root);
    const focused = focusedAmong(elements);
    const from = focused ?? this.spots.get(root)?.element;

    if (!from || !isShown(from)) {
      this.show(this.firstOf(root, elements));

      return;
    }

    if (from === focused && from instanceof HTMLSelectElement && !repeated) {
      if (direction === 'left' || direction === 'right') {
        stepChoice(from, direction === 'right' ? 1 : -1);

        return;
      }
    }

    const candidates = elements
      .filter((element) => element !== from && mayCross(from, element, direction))
      .map((element) => ({ item: element, box: element.getBoundingClientRect() }));
    const next = nearest(from.getBoundingClientRect(), candidates, direction);

    if (next) this.show(this.entryOf(from, next));
    else scrollFrom(from, direction);
  }

  /** The bar and the list are entered at what is open. */
  private entryOf(from: HTMLElement, next: HTMLElement): HTMLElement {
    const region = regionOf(next);

    if (!region || region === regionOf(from)) return next;

    return region.querySelector<HTMLElement>(`button${CURRENT}`) ?? next;
  }

  private accept() {
    const root = layer();
    const elements = usableIn(root);
    const focused = focusedAmong(elements);

    if (focused instanceof HTMLSelectElement) stepChoice(focused, 1);
    else if (focused) focused.click();
    else this.settle();
  }

  private back() {
    const root = layer();

    if (root instanceof HTMLDialogElement)
      root.dispatchEvent(new Event('cancel', { cancelable: true }));
    else if (root !== document.body)
      root.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }));
    else this.options?.goBack();
  }

  private turnPage(change: number) {
    if (layer() !== document.body) return;
    const pages = [...document.querySelectorAll<HTMLElement>('[data-region="bar"] nav button')];
    const open = pages.findIndex((page) => page.matches(CURRENT));

    this.startAfresh();
    pages[(open + change + pages.length) % pages.length]?.click();
  }

  /** The next page is entered where it begins, not near where the focus was on this one. */
  startAfresh() {
    this.spots.delete(document.body);
    if (this.inUse && document.activeElement instanceof HTMLElement) document.activeElement.blur();
  }

  /** What a page or a dialog is opened for, else its first control, else the open game. */
  private firstOf(root: HTMLElement, elements: HTMLElement[]): HTMLElement | undefined {
    const page = document.querySelector('[data-region="page"]');
    const inside = elements.filter((element) => root !== document.body || page?.contains(element));

    return (
      inside.find((element) => element.matches('.primary')) ??
      inside.at(0) ??
      elements.find((element) => element.matches(`[data-region="list"] ${CURRENT}`)) ??
      elements[0]
    );
  }

  private show(element: HTMLElement | undefined) {
    element?.focus({ preventScroll: true });
    element?.scrollIntoView({ block: 'nearest', inline: 'nearest' });
  }

  private remember(target: EventTarget | null) {
    if (target instanceof HTMLElement && target.matches(FOCUSABLE))
      this.spots.set(layer(), { element: target, box: target.getBoundingClientRect() });
  }

  /** Looks after the focus once the page has changed, and not between two of its changes. */
  private settle() {
    if (this.settling) return;
    this.settling = true;
    requestAnimationFrame(() => {
      this.settling = false;
      this.keepFocus();
    });
  }

  /** What had the focus can go away: a dialog closes, a row is removed. The focus goes on from there. */
  private keepFocus() {
    if (!this.inUse) return;
    const root = layer();
    const elements = usableIn(root);

    if (focusedAmong(elements)) return;
    const spot = this.spots.get(root);

    if (!spot) {
      this.show(this.firstOf(root, elements));
    } else if (isShown(spot.element)) {
      // Disabled while it works: the focus waits for it.
      if (isUsable(spot.element)) this.show(spot.element);
    } else {
      const byDistance = elements
        .map((element) => ({
          element,
          distance: centreDistance(spot.box, element.getBoundingClientRect())
        }))
        .sort((first, second) => first.distance - second.distance);

      this.show(byDistance[0]?.element);
    }
  }
}

export const controller = new Controller();
