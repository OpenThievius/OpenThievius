<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script lang="ts">
  import { sizeText } from '../lib/format';
  import { launcher } from '../lib/launcher.svelte';

  let dialog: HTMLDialogElement;

  const offer = $derived(launcher.update);
  const progress = $derived(launcher.updating);
  const percent = $derived(
    progress?.total ? Math.min(100, Math.floor((100 * progress.downloaded) / progress.total)) : null
  );

  $effect(() => dialog.showModal());

  function later(event: Event) {
    event.preventDefault();
    if (!progress) void launcher.putOffUpdate();
  }
</script>

<dialog bind:this={dialog} aria-labelledby="update-title" oncancel={later}>
  {#if offer}
    <h2 id="update-title">
      {offer.switch_to ? 'Change to' : 'Update to'} OpenThievius {offer.version}
    </h2>
    <p class="muted">
      You have {__LAUNCHER_VERSION__}. The launcher starts again by itself. Your saves and settings
      stay as they are.
    </p>
    {#if offer.notes}<p class="notes" data-controller-scroll>{offer.notes}</p>{/if}
    {#if progress}
      <progress max="100" value={percent}></progress>
      <p class="muted" role="status">
        {#if percent === 100}Installing…{:else}Downloading… {sizeText(
            progress.downloaded
          )}{progress.total ? ` of ${sizeText(progress.total)}` : ''}{/if}
      </p>
    {:else}
      {#if launcher.updateError}<p class="error" role="alert">{launcher.updateError}</p>{/if}
      <div class="buttons">
        <button onclick={later}>Later</button>
        <button class="primary" onclick={() => launcher.installUpdate()}>
          {offer.switch_to ? 'Change and restart' : 'Update and restart'}
        </button>
      </div>
    {/if}
  {/if}
</dialog>

<style>
  dialog {
    --control: var(--control-panel);
    --control-high: var(--control-panel-high);
    width: min(440px, calc(100vw - 40px));
    height: fit-content;
    padding: 18px;
    border: 0;
    border-radius: var(--radius);
    background: var(--panel);
    color: var(--text);
  }
  dialog[open] {
    display: grid;
    align-content: start;
    gap: 10px;
  }
  dialog::backdrop {
    background: rgb(0 0 0 / 0.6);
  }
  .notes {
    max-height: 160px;
    padding: 8px 10px;
    overflow: auto;
    border-radius: var(--radius-small);
    background: var(--ink-deep);
    font-size: 0.8125rem;
    overflow-wrap: anywhere;
    white-space: pre-wrap;
    user-select: text;
  }
  progress {
    width: 100%;
    accent-color: var(--accent);
  }
  .error {
    color: var(--error);
  }
  .buttons {
    display: flex;
    justify-content: flex-end;
    gap: 8px;
  }
</style>
