<script setup lang="ts">
import AppIcon from './AppIcon.vue'

withDefaults(
  defineProps<{
    title: string
    text?: string
    icon?: string
  }>(),
  { icon: 'spark', text: '' },
)
</script>

<template>
  <div class="empty-state">
    <span class="empty-mark">
      <AppIcon :name="icon" :size="24" />
    </span>
    <h3>{{ title }}</h3>
    <p v-if="text">{{ text }}</p>
    <slot />
  </div>
</template>
