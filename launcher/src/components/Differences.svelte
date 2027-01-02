<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- What the port does differently from the PlayStation 2 game: a row that folds its explanation open, and its switch. Adapted
     from OpenRAC's launcher/src/components/DifferencesBlock.svelte at 294bb624a647d0d5395a0b1554922fa75c3a502d
     (THIRD_PARTY_NOTICES.md). -->
<script lang="ts">
  import { launcher } from '../lib/launcher.svelte';
  import type { Change, GameId } from '../types';
  import Switch from './Switch.svelte';

  let { game, changes }: { game: GameId; changes: Change[] } = $props();

  let open = $state<Record<string, boolean>>({});
</script>

<section class="panel" aria-labelledby="changes-title">
  <h2 id="changes-title">Fixes and changes</h2>
  <p class="muted">
    What the port does differently from the PlayStation 2 game. A switch that is off plays as on a
    PlayStation 2.
  </p>
  <ul>
    {#each changes as change (change.key)}
      {@const id = `change-${change.key}`}
      <li>
        <div class="head">
          <button
            class={['fold', { open: open[change.key] }]}
            aria-expanded={open[change.key] ?? false}
            aria-controls={id}
            onclick={() => (open[change.key] = !open[change.key])}
          >
            {change.title}
          </button>
          <span class="state">{change.on ? 'On' : 'Original'}</span>
          <Switch
            label={change.title}
            on={change.on}
            onchange={(on) => void launcher.switchChange(game, change.key, on)}
          />
        </div>
        {#if open[change.key]}<p {id} class="explain">{change.description}</p>{/if}
      </li>
    {/each}
  </ul>
</section>

<style>
  ul {
    margin: 12px 0 0;
    padding: 0;
    border-top: 1px solid var(--line);
    list-style: none;
  }
  li + li {
    border-top: 1px solid var(--line);
  }
  .head {
    display: flex;
    align-items: center;
    gap: 12px;
    min-height: 48px;
  }
  .fold {
    flex: 1;
    justify-content: flex-start;
    margin-left: -12px;
    padding: 8px 12px;
    background: none;
    text-align: left;
    white-space: normal;
  }
  .fold::before {
    content: '';
    flex: none;
    border-top: 4px solid transparent;
    border-bottom: 4px solid transparent;
    border-left: 5px solid var(--soft);
    transition: rotate 0.15s var(--ease);
  }
  .fold.open::before {
    rotate: 90deg;
  }
  .state {
    font-size: 0.8125rem;
    color: var(--soft);
  }
  .explain {
    max-width: 72ch;
    padding: 0 0 12px 13px;
    font-size: 0.875rem;
    color: var(--soft);
  }
</style>
