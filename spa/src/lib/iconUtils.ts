import type { Component } from 'vue'
import * as icons from '@element-plus/icons-vue'

const iconMap = icons as unknown as Record<string, Component>

function toPascalCase(name: string): string {
  return name.split('-').map(p => p.charAt(0).toUpperCase() + p.slice(1)).join('')
}

/** Resolve an icon name (PascalCase or kebab-case) to an Element Plus icon component. */
export function resolveIcon(name: string): Component | undefined {
  return iconMap[name] ?? iconMap[toPascalCase(name)]
}
