import { describe, expect, it, vi } from 'vitest'
import { read, write } from '../lib/storage'
import { blockStorage } from './device'

describe('storage', () => {
  it('round-trips a value', () => {
    expect(write('k', [{ a: 1 }])).toBe(true)
    expect(read('k', [])).toEqual([{ a: 1 }])
  })

  it('gives the fallback for nothing or nonsense', () => {
    expect(read('k', 'none')).toBe('none')
    localStorage.setItem('k', '{not json')
    expect(read('k', 'none')).toBe('none')
  })

  it('swallows a blocked localStorage', () => {
    blockStorage(vi)
    expect(read('k', 'none')).toBe('none')
    expect(write('k', 1)).toBe(false)
  })
})
