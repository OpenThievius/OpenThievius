<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script lang="ts" module>
  const shapes = {
    games: 'M3 4h4v16H3zM9.5 4h4v16h-4zM16 5l3.8-1 4 15.2-3.8 1z',
    settings: 'M4 7h9M19 7h1M4 17h1M11 17h9M16 4.5a2.5 2.5 0 1 0 0 5 2.5 2.5 0 0 0 0-5zM8 14.5a2.5 2.5 0 1 0 0 5 2.5 2.5 0 0 0 0-5z',
    scan: 'M20 12a8 8 0 1 1-2.4-5.7M20 3v5h-5',
    disc: 'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM12 9.5a2.5 2.5 0 1 0 0 5 2.5 2.5 0 0 0 0-5z',
    save: 'M4 4h12l4 4v12H4zM8 4v5h7V4M8 20v-6h8v6',
    display: 'M3 5h18v11H3zM8 20h8M12 16v4',
    program: 'M3 5h18v14H3zM7 10l3 2.5L7 15M12.5 15H17',
    folder: 'M3 6h6l2 2.5h10V19H3z',
    close: 'M6 6l12 12M18 6L6 18'
  };
  export type IconName = keyof typeof shapes | 'play';
</script>

<script lang="ts">
  let { name, size = 18 }: { name: IconName; size?: number } = $props();
</script>

<svg width={size} height={size} viewBox="0 0 24 24" aria-hidden="true">
  {#if name === 'play'}
    <path d="M6 3.5v17L21 12z" fill="currentColor" />
  {:else}
    <path d={shapes[name]} fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" />
  {/if}
</svg>
