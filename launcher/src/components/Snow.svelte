<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<!-- Christmas mode: gentle snow over the window. It stands still when the system asks for less motion. -->
<script lang="ts">
  // Spread evenly, and the same at each start.
  const flakes = Array.from({ length: 40 }, (_, index) => ({
    left: (index * 61) % 100,
    size: 2 + (index % 4),
    seconds: 9 + ((index * 7) % 11),
    delay: (index * 13) % 17
  }));
</script>

<div aria-hidden="true">
  {#each flakes as flake, index (index)}
    <i
      style:left={`${flake.left}%`}
      style:width={`${flake.size}px`}
      style:height={`${flake.size}px`}
      style:animation-duration={`${flake.seconds}s`}
      style:animation-delay={`-${flake.delay}s`}
    ></i>
  {/each}
</div>

<style>
  div {
    position: fixed;
    inset: 0;
    z-index: 20;
    overflow: hidden;
    pointer-events: none;
  }
  i {
    position: absolute;
    top: -8px;
    border-radius: 50%;
    background: rgb(255 255 255 / 0.7);
    animation: fall linear infinite;
  }
  @keyframes fall {
    to {
      translate: 24px 102vh;
    }
  }
  @media (prefers-reduced-motion: reduce) {
    i {
      animation-play-state: paused;
    }
  }
</style>
