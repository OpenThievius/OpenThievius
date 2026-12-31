<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script lang="ts">
  import { onMount } from 'svelte';

  import GameList from './components/GameList.svelte';
  import GamePage from './components/GamePage.svelte';
  import Header from './components/Header.svelte';
  import Message from './components/Message.svelte';
  import ModsPage from './components/ModsPage.svelte';
  import SettingsPage from './components/SettingsPage.svelte';
  import UpdateWindow from './components/UpdateWindow.svelte';
  import { launcher } from './lib/launcher.svelte';

  onMount(() => launcher.start());
</script>

<div class="window">
  <Header />
  {#if launcher.page !== 'settings'}
    <div class="columns">
      <aside><GameList /></aside>
      <main>
        {#if launcher.page === 'mods'}<ModsPage />{:else}<GamePage />{/if}
      </main>
    </div>
  {:else}
    <main><SettingsPage /></main>
  {/if}
  <Message />
  {#if launcher.updateShown}<UpdateWindow />{/if}
</div>

<style>
  .window {
    display: grid;
    grid-template-rows: var(--header) minmax(0, 1fr);
    height: 100%;
  }
  .columns {
    display: grid;
    grid-template-columns: 264px minmax(0, 1fr);
    min-height: 0;
  }
  aside,
  main {
    min-height: 0;
    overflow: hidden auto;
  }
</style>
