<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script lang="ts">
  import { controller } from '../lib/controller.svelte';
  import { launcher } from '../lib/launcher.svelte';
  import Icon from './Icon.svelte';

  // Good news goes away by itself; what went wrong stays until it is closed.
  $effect(() => {
    const message = launcher.message;

    if (message?.tone !== 'success') return;
    const timer = setTimeout(() => (launcher.message = null), 5000);

    return () => clearTimeout(timer);
  });
</script>

<div class="place" class:raised={controller.family} role="status" data-controller-skip>
  {#if launcher.message}
    <div class={`message ${launcher.message.tone}`}>
      <span>{launcher.message.text}</span>
      <button aria-label="Close" onclick={() => (launcher.message = null)}>
        <Icon name="close" size={14} />
      </button>
    </div>
  {/if}
</div>

<style>
  .place {
    position: fixed;
    right: 20px;
    top: calc(var(--header) + 8px);
    z-index: 1;
    max-width: min(520px, calc(100vw - 40px));
  }
  /* Above what the controller's buttons do (HintBar). */
  .raised {
    bottom: 60px;
  }
  .message {
    display: flex;
    align-items: center;
    gap: 12px;
    padding: 10px 10px 10px 16px;
    border-radius: var(--radius);
    background: var(--control-panel-high);
    box-shadow: 0 8px 24px rgb(0 0 0 / 0.35);
    font-size: 0.875rem;
    overflow-wrap: anywhere;
    user-select: text;
  }
  .success {
    color: var(--ok);
  }
  .error {
    color: var(--error);
  }
  button {
    flex: none;
    min-height: 32px;
    padding: 8px;
    background: none;
    color: var(--soft);
  }
</style>
