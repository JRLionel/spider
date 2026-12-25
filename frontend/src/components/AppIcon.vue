<script setup lang="ts">
import { computed } from 'vue'

const props = withDefaults(
  defineProps<{
    name: string
    size?: number
  }>(),
  { size: 18 },
)

const icons: Record<string, string[]> = {
  link: [
    'M10 13a5 5 0 0 0 7.07 0l2-2a5 5 0 0 0-7.07-7.07l-1.1 1.1',
    'M14 11a5 5 0 0 0-7.07 0l-2 2a5 5 0 0 0 7.07 7.07l1.1-1.1',
  ],
  download: ['M12 3v12', 'm7 10 5 5 5-5', 'M4 21h16'],
  copy: [
    'M9 9h11v11a1 1 0 0 1-1 1H9a1 1 0 0 1-1-1z',
    'M15 5H5a1 1 0 0 0-1 1v10',
  ],
  check: ['m4 12.5 5 5L20 6.5'],
  trash: [
    'M4 7h16',
    'M6 7l1 12a2 2 0 0 0 2 2h6a2 2 0 0 0 2-2l1-12',
    'M9 7V4h6v3',
    'M10 11v6',
    'M14 11v6',
  ],
  refresh: ['M20.5 12a8.5 8.5 0 1 1-2.5-6', 'M20.5 4.5v5h-5'],
  folder: ['M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z'],
  alert: ['M12 3.5 21 19.5H3z', 'M12 9.5v4', 'M12 16.6v.2'],
  x: ['m6 6 12 12', 'm18 6-12 12'],
  play: ['M8.5 5.5v13l10-6.5z'],
  image: ['M4 5h16v14H4z', 'M8.5 10a1.5 1.5 0 1 0 0-.01', 'm4 16 5-5 4 4 3-3 4 4'],
  scan: ['M4 8V5a1 1 0 0 1 1-1h3', 'M16 4h3a1 1 0 0 1 1 1v3', 'M20 16v3a1 1 0 0 1-1 1h-3', 'M8 20H5a1 1 0 0 1-1-1v-3', 'M4 12h16'],
  globe: [
    'M21 12a9 9 0 1 0-18 0 9 9 0 0 0 18 0z',
    'M3 12h18',
    'M12 3a14 14 0 0 1 0 18',
    'M12 3a14 14 0 0 0 0 18',
  ],
  gear: [
    'M12 15.2a3.2 3.2 0 1 0 0-6.4 3.2 3.2 0 0 0 0 6.4z',
    'M19 12a7 7 0 0 0-.1-1.2l2-1.5-2-3.4-2.3 1a7 7 0 0 0-2-1.2L14.2 3h-4l-.4 2.7a7 7 0 0 0-2 1.2l-2.3-1-2 3.4 2 1.5a7 7 0 0 0 0 2.4l-2 1.5 2 3.4 2.3-1a7 7 0 0 0 2 1.2l.4 2.7h4l.4-2.7a7 7 0 0 0 2-1.2l2.3 1 2-3.4-2-1.5c.1-.4.1-.8.1-1.2z',
  ],
  clipboard: [
    'M9 4h6v3H9z',
    'M7 6H5a1 1 0 0 0-1 1v13a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1V7a1 1 0 0 0-1-1h-2',
  ],
  summary: [
    'M6 3h9l4 4v13a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1z',
    'M14 3v5h5',
    'M9 13h7',
    'M9 17h5',
  ],
  spark: ['M12 3v4', 'M12 17v4', 'M3 12h4', 'M17 12h4', 'm5.6 5.6 2.8 2.8', 'm15.6 15.6 2.8 2.8', 'm18.4 5.6-2.8 2.8', 'm8.4 15.6-2.8 2.8'],
  arrow: ['M5 12h14', 'm13 6 6 6-6 6'],
  clock: ['M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z', 'M12 7.5V12l3 1.8'],
  heart: ['M12 20.3s-7.2-4.4-9.1-8.9a5.1 5.1 0 0 1 9.1-3 5.1 5.1 0 0 1 9.1 3c-1.9 4.5-9.1 8.9-9.1 8.9z'],
  music: ['M9 18V5l12-2v13', 'M9 18a3 3 0 1 1-6 0 3 3 0 0 1 6 0z', 'M21 16a3 3 0 1 1-6 0 3 3 0 0 1 6 0z'],
}

const paths = computed(() => icons[props.name] || icons.link)
</script>

<template>
  <svg
    :width="size"
    :height="size"
    viewBox="0 0 24 24"
    fill="none"
    stroke="currentColor"
    stroke-width="1.7"
    stroke-linecap="round"
    stroke-linejoin="round"
    aria-hidden="true"
  >
    <path v-for="(d, i) in paths" :key="i" :d="d" />
  </svg>
</template>
