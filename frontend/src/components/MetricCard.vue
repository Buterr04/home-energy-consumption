<script setup lang="ts">
import AppIcon from './AppIcon.vue'
import SparklineChart from './SparklineChart.vue'
import SpotlightCard from './SpotlightCard.vue'

export interface DashboardMetric {
  label: string
  value: string
  unit: string
  icon: string
  color: string
  soft: string
  trend: string
  tone: string
  note: string
}

defineProps<{
  metric: DashboardMetric
  sparklineValues: number[]
}>()
</script>

<template>
  <SpotlightCard
    class="metric-card"
    role="article"
    :aria-label="metric.label"
    :spotlight-color="metric.color"
    :style="{
      '--metric-color': metric.color,
      '--metric-soft': metric.soft
    }"
  >
    <div class="metric-top">
      <span class="metric-label">{{ metric.label }}</span>
      <span class="metric-icon"><AppIcon :name="metric.icon" :size="13" /></span>
    </div>
    <div class="metric-value">
      {{ metric.value }}<small>{{ metric.unit }}</small>
    </div>
    <div class="metric-bottom">
      <span class="trend-pill" :class="metric.tone">{{ metric.trend }}</span>
      <span class="metric-note">{{ metric.note }}</span>
    </div>
    <SparklineChart
      class="metric-spark"
      :values="sparklineValues"
      :color="metric.color"
    />
  </SpotlightCard>
</template>
