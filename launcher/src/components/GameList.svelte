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

  function stateOf(game: GameId): State {
    if (launcher.page === 'mods')
      return launcher.isModdable(game)
        ? { text: 'Ready to mod', tone: 'ok' }
        : { text: 'Not moddable yet', tone: 'off' };

    return playStates[launcher.isPlayable(game) ? launcher.stepOf(game) : 'not-playable'];
  }
</script>

<nav aria-label="Games">
  {#each games as game (game.id)}
    {@const state = stateOf(game.id)}
    <button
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
    display: flex;
    flex-direction: column;
    gap: 4px;
    padding: 20px 10px;
  }
  button {
    justify-content: flex-start;
    gap: 12px;
    width: 100%;
    padding: 8px;
    background: none;
    text-align: left;
    white-space: normal;
  }
  button:hover:not([aria-current]) {
    background: color-mix(in srgb, var(--text) 6%, transparent);
  }
  button[aria-current],
  button[aria-current]:hover {
    background: color-mix(in srgb, var(--accent) 24%, transparent);
  }
  .disc {
    flex: none;
    width: 56px;
    height: 56px;
    transition: scale 0.28s var(--ease);
  }
  [aria-current] .disc {
    scale: 1.08;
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
