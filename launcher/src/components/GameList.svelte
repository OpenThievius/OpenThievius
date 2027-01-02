<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script lang="ts">
  import { games } from '../lib/games';
  import { launcher, type Step } from '../lib/launcher.svelte';
  import type { GameId } from '../types';
  import GameDisc from './GameDisc.svelte';

  interface State {
    text: string;
    tone: 'ok' | 'wait' | 'off';
  }

  const playStates: Record<Step, State> = {
    'not-playable': { text: 'Not playable yet', tone: 'off' },
    running: { text: 'Running', tone: 'ok' },
    building: { text: 'Compiling…', tone: 'wait' },
    'setting-up': { text: 'Checking the disc…', tone: 'wait' },
    scanning: { text: 'Looking for the disc…', tone: 'wait' },
    'choose-disc': { text: 'Needs your disc', tone: 'wait' },
    build: { text: 'Ready to compile', tone: 'wait' },
    play: { text: 'Ready to play', tone: 'ok' }
  };

  let list = $state<HTMLElement | null>(null);
  let marker = $state<{ top: number; height: number } | null>(null);

  $effect(() => {
    const on = list?.querySelector<HTMLElement>(`[data-game="${launcher.selectedGame}"]`);

    marker = on ? { top: on.offsetTop, height: on.offsetHeight } : null;
  });

  function stateOf(game: GameId): State {
    if (launcher.page === 'mods')
      return launcher.isModdable(game)
        ? { text: 'Ready to mod', tone: 'ok' }
        : { text: 'Not moddable yet', tone: 'off' };

    return playStates[launcher.isPlayable(game) ? launcher.stepOf(game) : 'not-playable'];
  }
</script>

<nav aria-label="Games" bind:this={list}>
  {#if marker}<span
      class="marker"
      style={`translate: 0 ${marker.top}px; height: ${marker.height}px`}
      aria-hidden="true"
    ></span>{/if}
  {#each games as game (game.id)}
    {@const state = stateOf(game.id)}
    <button
      data-game={game.id}
      aria-current={launcher.selectedGame === game.id ? 'page' : undefined}
      onclick={() => (launcher.selectedGame = game.id)}
    >
      <span class="disc"><GameDisc {game} /></span>
      <span class="text">
        <span class="name">{game.series}:<br />{game.name}</span>
        <span class={`state ${state.tone}`}>{state.text}</span>
      </span>
    </button>
  {/each}
</nav>

<style>
  nav {
    position: relative;
    display: flex;
    flex-direction: column;
    gap: 4px;
    padding: 20px 10px;
  }
  .marker {
    position: absolute;
    top: 0;
    right: 10px;
    left: 10px;
    border-radius: var(--radius-small);
    background: color-mix(in srgb, var(--accent) 22%, transparent);
    transition:
      translate 0.28s var(--ease),
      height 0.28s var(--ease);
  }
  button {
    position: relative;
    justify-content: flex-start;
    gap: 12px;
    width: 100%;
    padding: 8px;
    background: none;
    text-align: left;
    white-space: normal;
  }
  button:hover:not([aria-current]) {
    background: var(--control);
    translate: 2px 0;
  }
  button[aria-current]:hover {
    background: none;
  }
  .disc {
    flex: none;
    width: 58px;
    height: 58px;
    margin: -2px 0;
    opacity: 0.85;
    transition:
      width 0.28s var(--ease),
      height 0.28s var(--ease),
      margin 0.28s var(--ease),
      rotate 0.5s cubic-bezier(0.34, 1.45, 0.64, 1),
      opacity 0.2s;
  }
  button:hover .disc {
    rotate: 10deg;
    opacity: 1;
  }
  [aria-current] .disc {
    width: 64px;
    height: 64px;
    margin: -5px 0;
    opacity: 1;
  }
  [aria-current] .disc,
  [aria-current]:hover .disc {
    rotate: -8deg;
  }
  .text {
    display: grid;
    gap: 4px;
    min-width: 0;
  }
  .name {
    font-size: 0.8125rem;
    line-height: 1.3;
  }
  [aria-current] .name {
    color: var(--accent-text);
  }
  .state {
    display: flex;
    align-items: center;
    gap: 6px;
    font-size: 0.75rem;
    font-weight: 400;
  }
  .state::before {
    content: '';
    width: 6px;
    height: 6px;
    flex: none;
    border-radius: 50%;
    background: currentColor;
  }
  .ok {
    color: var(--ok);
  }
  .wait {
    color: var(--accent-text);
  }
  .off {
    color: var(--dim);
  }
</style>
