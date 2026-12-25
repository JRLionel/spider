<script setup lang="ts">
import { PLATFORM_GROUPS, type PlatformKey } from '../../utils/platforms'

defineProps<{
  selectedKey: PlatformKey | ''
  detectedKey: PlatformKey | ''
  status: string
}>()

const emit = defineEmits<{
  select: [PlatformKey]
  auto: []
}>()
</script>

<template>
  <div class="source-bay">
    <div class="bay-head">
      <div class="step-title"><span>01</span>选择来源</div>
      <button
        type="button"
        class="auto-switch"
        :class="{ 'is-active': !selectedKey }"
        :aria-pressed="!selectedKey"
        @click="emit('auto')"
      >
        <span class="auto-light"></span>
        {{ status }}
      </button>
    </div>

    <div class="platform-groups">
      <section v-for="group in PLATFORM_GROUPS" :key="group.label" class="platform-group">
        <div class="group-label">{{ group.label }}</div>
        <div class="channel-row">
          <button
            v-for="item in group.items"
            :key="item.key"
            type="button"
            class="platform-channel"
            :class="{
              'is-selected': selectedKey === item.key,
              'is-detected': !selectedKey && detectedKey === item.key,
            }"
            :style="{ '--channel': item.color }"
            :aria-pressed="selectedKey === item.key"
            @click="emit('select', item.key)"
          >
            <span class="channel-mark">{{ item.mark }}</span>
            <span class="channel-copy">
              <strong>{{ item.label }}</strong>
              <small>{{ item.kind }}</small>
            </span>
            <span class="channel-light" aria-hidden="true"></span>
          </button>
        </div>
      </section>
    </div>
  </div>
</template>

<style scoped>
.source-bay {
  min-width: 0;
  padding: 24px 28px;
  border-right: 1px solid var(--line);
  background: var(--surface);
}

.bay-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  min-height: 28px;
  margin-bottom: 16px;
}

.step-title {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-size: 15px;
  font-weight: 600;
  color: var(--ink);
}

.step-title span {
  display: grid;
  place-items: center;
  width: 24px;
  height: 24px;
  border-radius: var(--radius-sm);
  background: var(--signal-soft);
  color: var(--signal-deep);
  font-family: var(--font-mono);
  font-size: 11px;
  font-weight: 600;
}

.auto-switch {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  height: 32px;
  padding: 0 12px;
  border: 0;
  border-radius: var(--radius-full);
  background: transparent;
  color: var(--muted);
  font-size: 13px;
  cursor: pointer;
  transition:
    background var(--dur-fast) var(--ease),
    color var(--dur-fast) var(--ease);
}

.auto-switch:hover {
  background: var(--fill-secondary);
  color: var(--ink);
}

.auto-switch.is-active {
  background: var(--signal-soft);
  color: var(--signal);
  font-weight: 500;
}

.auto-light {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--faint);
  transition: background var(--dur-fast) var(--ease), box-shadow var(--dur-fast) var(--ease);
}

.auto-switch.is-active .auto-light {
  background: var(--signal);
  box-shadow: 0 0 0 3px var(--signal-glow);
}

.platform-groups {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.group-label {
  margin-bottom: 8px;
  font-size: 12px;
  font-weight: 600;
  color: var(--faint);
}

.channel-row {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px;
}

.platform-channel {
  position: relative;
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
  min-height: 60px;
  padding: 10px 12px;
  overflow: hidden;
  border: 1px solid var(--line);
  border-radius: var(--radius-md);
  background: var(--fill-tertiary);
  color: var(--ink);
  text-align: left;
  cursor: pointer;
  transition:
    transform var(--dur-fast) var(--ease-spring),
    border-color var(--dur-fast) var(--ease),
    background var(--dur-fast) var(--ease),
    box-shadow var(--dur-fast) var(--ease);
}

.platform-channel:hover {
  transform: translateY(-1px);
  border-color: var(--line-strong);
  background: var(--surface);
  box-shadow: var(--shadow-card);
}

.platform-channel:active {
  transform: scale(0.98);
}

.platform-channel.is-detected {
  border-color: color-mix(in srgb, var(--channel) 50%, transparent);
  background: var(--surface);
}

.platform-channel.is-selected {
  border-color: var(--signal);
  background: var(--signal-soft);
  box-shadow: 0 0 0 3px var(--signal-glow);
}

.channel-mark {
  display: grid;
  place-items: center;
  flex-shrink: 0;
  width: 32px;
  height: 32px;
  border-radius: var(--radius-sm);
  background: var(--channel);
  color: #ffffff;
  font-family: var(--font-display);
  font-size: 15px;
  font-weight: 700;
}

.channel-copy {
  display: flex;
  flex-direction: column;
  min-width: 0;
  line-height: 1.3;
}

.channel-copy strong {
  overflow: hidden;
  font-size: 13.5px;
  font-weight: 600;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.channel-copy small {
  margin-top: 2px;
  color: var(--faint);
  font-size: 11px;
}

.channel-light {
  position: absolute;
  top: 10px;
  right: 10px;
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--line-strong);
}

.platform-channel.is-detected .channel-light {
  background: var(--channel);
  box-shadow: 0 0 0 3px color-mix(in srgb, var(--channel) 16%, transparent);
}

.platform-channel.is-selected .channel-light {
  background: var(--signal);
}

@media (max-width: 1080px) {
  .source-bay {
    border-right: 0;
    border-bottom: 1px solid var(--line);
  }

  .platform-groups {
    display: grid;
    grid-template-columns: minmax(0, 1.5fr) minmax(0, 1fr);
    gap: 16px;
  }

  .channel-row {
    grid-template-columns: repeat(auto-fit, minmax(118px, 1fr));
  }
}

@media (max-width: 720px) {
  .source-bay {
    padding: 20px 16px;
  }

  .platform-groups {
    grid-template-columns: 1fr;
  }

  .channel-row {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 440px) {
  .channel-row {
    grid-template-columns: 1fr;
  }

  .platform-channel {
    min-height: 56px;
  }
}
</style>
