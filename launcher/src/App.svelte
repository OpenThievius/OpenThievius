<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script lang="ts">
  import { onMount } from 'svelte';

  import FilePicker from './components/FilePicker.svelte';
  import GameList from './components/GameList.svelte';
  import GamePage from './components/GamePage.svelte';
  import Header from './components/Header.svelte';
  import HintBar from './components/HintBar.svelte';
  import Message from './components/Message.svelte';
  import ModsPage from './components/ModsPage.svelte';
  import SettingsPage from './components/SettingsPage.svelte';
  import Snow from './components/Snow.svelte';
  import UpdateWindow from './components/UpdateWindow.svelte';
  import { controller } from './lib/controller.svelte';
  import { launcher } from './lib/launcher.svelte';
  import { applyLook } from './lib/look';

  $effect(() => {
    if (launcher.preferences) applyLook(launcher.preferences, launcher.selectedGame);
  });

  onMount(() => {
    const stops = [
      controller.start({ goBack: () => launcher.goBack(), isBusy: () => !!launcher.running }),
      launcher.start()
    ];

    return () => stops.forEach((stop) => stop());
  });
</script>

<div class="window">
  <Header />
  {#if launcher.page !== 'settings'}
    <div class="columns">
      <aside data-region="list"><GameList /></aside>
      <main data-region="page">
        {#if launcher.page === 'mods'}<ModsPage />{:else}<GamePage />{/if}
      </main>
    </div>
  {:else}
    <main data-region="page"><SettingsPage /></main>
  {/if}
  <HintBar />
  <Message />
  {#if launcher.picking}
    <FilePicker request={launcher.picking} onpick={(path) => launcher.picked(path)} />
  {/if}
  {#if launcher.updateShown}<UpdateWindow />{/if}
  {#if launcher.preferences?.christmas}<Snow />{/if}
</div>

<style>
  .window {
    display: grid;
    grid-template-rows: var(--header) minmax(0, 1fr) auto;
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
