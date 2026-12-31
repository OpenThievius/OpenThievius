<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- The three dots beside the main button. Adapted from OpenRAC's launcher/src/components/Menu.svelte at
     79f28d33cb275df8342a91a02ae62d5740355675 (THIRD_PARTY_NOTICES.md): only the dots and plain actions are kept. -->
<script lang="ts" module>
  import type { IconName } from './Icon.svelte';

  export interface MenuItem {
    label: string;
    icon: IconName;
    disabled?: boolean;
    run: () => void;
  }
</script>

<script lang="ts">
  import Icon from './Icon.svelte';

  const GAP = 8;

  let { items, label = 'More actions' }: { items: MenuItem[]; label?: string } = $props();

  let open = $state(false);
  let root = $state<HTMLElement | null>(null);
  let list = $state<HTMLElement | null>(null);
  let trigger = $state<HTMLElement | null>(null);

  // A popover is in the browser's top layer: the picture band cannot cut it off.
  $effect(() => {
    if (!list || !root) return;
    list.showPopover();
    const at = root.getBoundingClientRect();
    const below = at.bottom + GAP + list.offsetHeight <= window.innerHeight - GAP;

    list.style.top = `${below ? at.bottom + GAP : Math.max(GAP, at.top - GAP - list.offsetHeight)}px`;
    list.style.left = `${Math.max(GAP, at.right - list.offsetWidth)}px`;
    entries()[0]?.focus({ preventScroll: true });
  });

  $effect(() => {
    if (!open) return;

    const outside = (event: MouseEvent) => {
      if (!root?.contains(event.target as Node)) open = false;
    };
    const close = () => (open = false);

    window.addEventListener('mousedown', outside);
    window.addEventListener('resize', close);
    window.addEventListener('scroll', close, true);

    return () => {
      window.removeEventListener('mousedown', outside);
      window.removeEventListener('resize', close);
      window.removeEventListener('scroll', close, true);
    };
  });

  function entries(): HTMLElement[] {
    return [...(list?.querySelectorAll<HTMLElement>('[role="menuitem"]:not(:disabled)') ?? [])];
  }

  function move(event: KeyboardEvent) {
    if (event.key === 'Escape' || event.key === 'Tab') {
      event.preventDefault();
      open = false;
      trigger?.focus();

      return;
    }

    const all = entries();
    const current = all.indexOf(document.activeElement as HTMLElement);
    const targets: Record<string, number> = {
      ArrowDown: (current + 1) % all.length,
      ArrowUp: (current - 1 + all.length) % all.length,
      Home: 0,
      End: all.length - 1
    };

    if (!(event.key in targets)) return;
    event.preventDefault();
    all[targets[event.key]]?.focus();
  }

  function choose(item: MenuItem) {
    open = false;
    trigger?.focus();
    item.run();
  }
</script>

<div class="menu" bind:this={root}>
  <button
    class="trigger"
    bind:this={trigger}
    aria-label={label}
    title={label}
    aria-haspopup="menu"
    aria-expanded={open}
    onclick={() => (open = !open)}
  >
    <Icon name="more" size={20} />
  </button>
  {#if open}
    <div class="list" role="menu" popover="manual" tabindex="-1" bind:this={list} onkeydown={move}>
      {#each items as item (item.label)}
        <button role="menuitem" tabindex="-1" disabled={item.disabled} onclick={() => choose(item)}>
          <Icon name={item.icon} size={16} />{item.label}
        </button>
      {/each}
    </div>
  {/if}
</div>

<style>
  .menu {
    display: inline-flex;
  }
  .trigger {
    width: 48px;
    height: 48px;
    padding: 0;
  }
  .list {
    position: fixed;
    inset: auto;
    flex-direction: column;
    /* Said outright: WebKit stretches a popover to the window's height otherwise. */
    height: max-content;
    min-width: 230px;
    margin: 0;
    padding: 6px;
    border: 0;
    border-radius: var(--radius-small);
    background: var(--panel-high);
    color: inherit;
    box-shadow: 0 8px 24px rgb(0 0 0 / 0.35);
  }
  .list:popover-open {
    display: flex;
  }
  .list button {
    justify-content: flex-start;
    padding: 9px 12px;
    background: none;
    font-weight: 500;
    outline-offset: -2px;
  }
  .list button:hover:not(:disabled),
  .list button:focus-visible {
    background: var(--control-panel-high);
  }
</style>
