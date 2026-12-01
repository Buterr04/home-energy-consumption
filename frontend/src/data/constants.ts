import { t } from '../i18n'

export const PALETTE = ['#0a84ff', '#30d158', '#ff9f0a', '#bf5af2', '#ff375f'] as const
export const APPLIANCE_COLORS = ['#0a84ff', '#30d158', '#ff9f0a', '#bf5af2', '#ff375f', '#8e8e93'] as const

const APPLIANCE_KEYS: Record<string, string> = {
  'Air Conditioning': 'airConditioning',
  Computer: 'computer',
  Dishwasher: 'dishwasher',
  Fridge: 'fridge',
  Heater: 'heater',
  Lights: 'lights',
  Microwave: 'microwave',
  Other: 'other',
  Oven: 'oven',
  TV: 'tv',
  'Washing Machine': 'washingMachine'
}

export function applianceLabel(name: string): string {
  const key = APPLIANCE_KEYS[name]
  return key ? t(`appliance.${key}`) : name
}
