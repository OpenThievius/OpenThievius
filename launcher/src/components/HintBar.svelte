<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<!-- What the controller's buttons do. It is there only while a controller is used. -->
<script lang="ts">
  import { controller } from '../lib/controller.svelte';
  import { launcher } from '../lib/launcher.svelte';

  const isPlayStation = $derived(controller.family === 'playstation');
  // A Steam Deck has the letters of one kind and the shoulder buttons of the other.
  const shoulders = $derived(
    isPlayStation || launcher.snapshot?.handheld ? ['L1', 'R1'] : ['LB', 'RB']
  );
</script>

{#if controller.family}
  <footer>
    <span><kbd>{isPlayStation ? '✕' : 'A'}</kbd>Select</span>
    <span><kbd>{isPlayStation ? '○' : 'B'}</kbd>Back</span>
    <span class="wide"><kbd>{shoulders[0]}</kbd><kbd>{shoulders[1]}</kbd>Change page</span>
  </footer>
{/if}

<style>
  footer {
    display: flex;
    justify-content: flex-end;
    gap: 22px;
    padding: 8px 20px;
    background: var(--ink-deep);
    color: var(--soft);
    font-size: 0.8125rem;
  }
  span {
    display: inline-flex;
    align-items: center;
    gap: 8px;
  }
  kbd {
    display: inline-grid;
    place-items: center;
    min-width: 24px;
    height: 24px;
    border-radius: 12px;
    background: var(--control-panel-high);
    color: var(--text);
    font: 700 0.75rem/1 var(--font);
  }
  .wide kbd {
    padding: 0 8px;
    border-radius: var(--radius-tiny);
  }
</style>
