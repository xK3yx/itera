import { describe, expect, it } from 'vitest'
import { dayLabel, endOfToday, hoursLabel, monthLabel } from '../lib/dates'

const now = new Date(2026, 11, 22, 20)

describe('dates', () => {
  it('names today and tomorrow, and adds the year when it is another', () => {
    expect(dayLabel(new Date(2026, 11, 22, 1).toISOString(), now)).toBe('Today')
    expect(dayLabel(new Date(2026, 11, 23, 23).toISOString(), now)).toBe('Tomorrow')
    expect(dayLabel(new Date(2026, 11, 25).toISOString(), now)).toBe('25 December')
    expect(dayLabel(new Date(2027, 0, 3).toISOString(), now)).toBe('3 January 2027')
  })

  it('ends today at the last moment of the local day', () => {
    expect(endOfToday(now)).toBe(new Date(2026, 11, 22, 23, 59, 59, 999).toISOString())
  })

  it('labels a month and a number of hours', () => {
    expect(monthLabel(new Date(2027, 0, 15).toISOString())).toBe('January 2027')
    expect(hoursLabel(8)).toBe('about 8 h')
    expect(hoursLabel(2.5)).toBe('about 2.5 h')
  })
})
