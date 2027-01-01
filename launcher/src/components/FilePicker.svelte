<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<!-- Picks a file or a folder with a controller or a finger: the system's own window needs a mouse. -->
<script lang="ts">
  import { invoke } from '@tauri-apps/api/core';
  import { tick } from 'svelte';

  import type { PickRequest } from '../lib/launcher.svelte';
  import type { FolderEntry, FolderListing } from '../types';
  import Icon from './Icon.svelte';

  let { request, onpick }: { request: PickRequest; onpick: (path: string | null) => void } =
    $props();

  let dialog: HTMLDialogElement;
  let rows: HTMLElement;
  let places = $state<FolderEntry[]>([]);
  let listing = $state<FolderListing | null>(null);
  let error = $state('');
  /** The folder asked for last: a slow drive can answer after the player went elsewhere. */
  let wanted = '';

  const files = $derived(request.directory ? [] : (listing?.files ?? []));

  $effect(() => {
    dialog.showModal();
    void begin();
  });

  async function begin() {
    places = await invoke<FolderEntry[]>('list_places');
    if (request.start && (await open(request.start))) return;
    // The folder kept in the settings can be on a card that is not there.
    if (places[0]) await open(places[0].path);
  }

  /** Shows a folder, with the focus on `from` when it is in there. Tells whether it could be read. */
  async function open(path: string, from = ''): Promise<boolean> {
    wanted = path;

    try {
      const found = await invoke<FolderListing>('list_folder', {
        path,
        extensions: request.extensions ?? []
      });

      if (wanted !== path) return true;
      listing = found;
      error = '';
    } catch (reason) {
      if (wanted === path) error = String(reason);

      return false;
    }

    await tick();
    const entries = [...rows.querySelectorAll<HTMLElement>('button')];
    const first = entries.find((entry) => !entry.matches('.up')) ?? entries.at(0);

    (entries.find((entry) => entry.dataset.path === from) ?? first)?.focus();

    return true;
  }

  function cancel(event: Event) {
    event.preventDefault();
    onpick(null);
  }
</script>

<dialog bind:this={dialog} aria-labelledby="picker-title" oncancel={cancel}>
  <div class="top">
    <h2 id="picker-title">{request.title}</h2>
    <button onclick={cancel}>Cancel</button>
    {#if request.directory}
      <button class="primary" disabled={!listing} onclick={() => onpick(listing?.path ?? null)}>
        Use this folder
      </button>
    {/if}
  </div>
  <div class="places">
    {#each places as place (place.path)}
      <button aria-pressed={listing?.path === place.path} onclick={() => open(place.path)}>
        {place.name}
      </button>
    {/each}
  </div>
  <p class="path" title={listing?.path}>{listing?.path ?? ''}</p>
  {#if error}<p class="error" role="alert">{error}</p>{/if}
  <div class="rows" bind:this={rows}>
    {#if listing?.parent}
      {@const { parent, path } = listing}
      <button class="up" onclick={() => open(parent, path)}>
        <span class="turned"><Icon name="down" size={16} /></span>Folder above
      </button>
    {/if}
    {#each listing?.folders ?? [] as folder (folder.path)}
      <button data-path={folder.path} onclick={() => open(folder.path)}>
        <Icon name="folder" size={16} /><span class="name">{folder.name}</span>
      </button>
    {/each}
    {#each files as file (file.path)}
      <button class="file" data-path={file.path} onclick={() => onpick(file.path)}>
        <Icon name={request.extensions ? 'disc' : 'program'} size={16} />
        <span class="name">{file.name}</span>
      </button>
    {/each}
    {#if listing && listing.folders.length + files.length === 0}
      <p class="muted">{request.directory ? 'No folders in here.' : 'Nothing to pick in here.'}</p>
    {/if}
  </div>
</dialog>

<style>
  dialog {
    --control: var(--control-panel);
    --control-high: var(--control-panel-high);
    width: min(820px, calc(100vw - 40px));
    height: min(620px, calc(100vh - 100px));
    padding: 22px;
    overflow: hidden;
    border: 0;
    border-radius: var(--radius);
    background: var(--panel);
    color: var(--text);
  }
  dialog[open] {
    display: flex;
    flex-direction: column;
    gap: 12px;
  }
  dialog::backdrop {
    background: rgb(0 0 0 / 0.6);
  }
  .top,
  .places {
    display: flex;
    flex: none;
    align-items: center;
    gap: 8px;
  }
  .top h2 {
    flex: 1;
  }
  .places {
    flex-wrap: wrap;
  }
  .places [aria-pressed='true'] {
    background: var(--on-fill);
    color: var(--accent-text);
  }
  .path {
    flex: none;
  }
  .error {
    color: var(--error);
  }
  .rows {
    display: flex;
    flex: 1;
    flex-direction: column;
    gap: 2px;
    min-height: 0;
    /* Room for the ring of the focus, which the edge would cut. */
    margin: 0 -6px;
    padding: 6px;
    overflow: hidden auto;
  }
  .rows button {
    flex: none;
    justify-content: flex-start;
    min-height: 44px;
    background: none;
    font-weight: 500;
  }
  .rows button:hover {
    background: var(--control);
  }
  .rows p {
    padding: 12px 16px;
  }
  .name {
    overflow: hidden;
    text-overflow: ellipsis;
  }
  .file {
    color: var(--accent-light);
  }
  .turned {
    display: inline-flex;
    rotate: 180deg;
  }
</style>
