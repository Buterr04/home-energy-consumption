<script setup lang="ts">
import { computed } from 'vue'
import { i18n, setLocale, t, type Locale } from '../i18n'

const activeLocale = computed(() => i18n.locale)

function choose(locale: Locale): void {
  if (locale === activeLocale.value) return
  setLocale(locale)
}
</script>

<template>
  <div
    class="language-switch"
    role="group"
    :aria-label="t('language.label')"
  >
    <button
      type="button"
      :class="{ active: activeLocale === 'zh' }"
      :aria-pressed="activeLocale === 'zh'"
      @click="choose('zh')"
    >
      {{ t('language.zh') }}
    </button>
    <button
      type="button"
      :class="{ active: activeLocale === 'en' }"
      :aria-pressed="activeLocale === 'en'"
      @click="choose('en')"
    >
      {{ t('language.en') }}
    </button>
  </div>
</template>
