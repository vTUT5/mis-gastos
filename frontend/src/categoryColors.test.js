import { describe, expect, it } from 'vitest'
import { CATEGORY_COLORS, colorFor } from './categoryColors'

const HEX = /^#[0-9a-f]{6}$/i

describe('colorFor', () => {
  it('returns the fixed color for known categories', () => {
    expect(colorFor('Supermercado')).toBe('#2f9e44')
    expect(colorFor('Sin categoría')).toBe('#868e96')
  })
  it('is stable across calls', () => {
    expect(colorFor('Categoria Nueva')).toBe(colorFor('Categoria Nueva'))
  })
  it('returns a valid color for unknown categories', () => {
    for (const name of ['Mascotas', 'xyz', '']) expect(colorFor(name)).toMatch(HEX)
  })
  it('has no repeated colors in the map nor between map and fallbacks', () => {
    const colors = Object.values(CATEGORY_COLORS).map((c) => c.toLowerCase())
    expect(new Set(colors).size).toBe(colors.length)
    // Las categorías desconocidas no deben coincidir con ninguna conocida.
    for (const name of ['Mascotas', 'xyz', 'abc', 'Otra', 'Zeta', 'Hogar', 'Viajes']) {
      expect(colors).not.toContain(colorFor(name).toLowerCase())
    }
  })
  it('does not throw on null/undefined', () => {
    expect(colorFor(undefined)).toMatch(HEX)
    expect(colorFor(null)).toMatch(HEX)
  })
})
