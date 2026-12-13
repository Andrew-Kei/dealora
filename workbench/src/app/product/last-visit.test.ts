// @vitest-environment jsdom
// While the page is out of sight, the browser tab counts what she has said
// since the boss looked away; it clears the moment they look again.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { saidSince } from './conversation/since-last-visit'
import { $awaySince, trackVisits } from './last-visit'

const at = (iso: string) => new Date(iso)
const her = (iso: string) => ({ role: 'assistant', createdAt: at(iso), content: [{ type: 'text', text: '…' }] })
const boss = (iso: string, text = '進度如何？') => ({ role: 'user', createdAt: at(iso), content: [{ type: 'text', text }] })

describe('what she has said since a moment', () => {
  const left = Date.parse('2026-12-07T13:00:00+08:00')

  it('counts her messages after it, newest first', () => {
    const messages = [her('2026-12-07T12:50:00+08:00'), her('2026-12-07T13:05:00+08:00'), her('2026-12-07T13:20:00+08:00')]

    expect(saidSince(messages, left)).toEqual({ bossSpoke: false, said: 2 })
  })

  it('stops at the latest thing the boss wrote, and says they wrote it', () => {
    const messages = [
      her('2026-12-07T13:05:00+08:00'),
      boss('2026-12-07T13:10:00+08:00', '【老板在 Telegram 上说】\n報個價\n（你这一轮最后的回复会原样发到老板的 Telegram。）'),
      her('2026-12-07T13:11:00+08:00')
    ]

    expect(saidSince(messages, left)).toEqual({ bossSpoke: true, said: 1 })
  })

  it('does not take an event the system delivered, or the runtime notice, for the boss', () => {
    const messages = [
      boss('2026-12-07T13:05:00+08:00', '【事件 #31｜客户回信】（系统送达，不是老板的话）\nVincent 回信了'),
      her('2026-12-07T13:06:00+08:00'),
      boss('2026-12-07T13:07:00+08:00', '[ASYNC DELEGATION BATCH COMPLETE — deleg_45f752e8]'),
      her('2026-12-07T13:08:00+08:00')
    ]

    expect(saidSince(messages, left)).toEqual({ bossSpoke: false, said: 2 })
  })
})

describe('the moment the boss looked away', () => {
  let focused = true

  let stop: () => void = () => {}

  beforeEach(() => {
    focused = true
    vi.spyOn(document, 'hasFocus').mockImplementation(() => focused)
  })

  afterEach(() => {
    stop()
    vi.restoreAllMocks()
    window.localStorage.clear()
  })

  it('is written down when the page loses focus, kept while away, and cleared on return', () => {
    stop = trackVisits()
    expect($awaySince.get()).toBeNull()

    vi.spyOn(Date, 'now').mockReturnValue(1_000_000)
    focused = false
    window.dispatchEvent(new Event('blur'))
    expect($awaySince.get()).toBe(1_000_000)

    vi.spyOn(Date, 'now').mockReturnValue(1_060_000)
    document.dispatchEvent(new Event('visibilitychange'))
    expect($awaySince.get()).toBe(1_000_000)

    focused = true
    window.dispatchEvent(new Event('focus'))
    expect($awaySince.get()).toBeNull()
  })

  it('starts at once for a page opened out of sight', () => {
    focused = false
    stop = trackVisits()

    expect($awaySince.get()).not.toBeNull()
  })
})
