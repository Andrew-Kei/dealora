// The line in the conversation that says where the boss left off, the count
// behind the unread mark on the employee's row, and the browser tab's count.
// See `../last-visit`.

import { useAuiState } from '@assistant-ui/react'
import { useStore } from '@nanostores/react'
import { useEffect, useRef } from 'react'

import { $awayCount, $awaySince, $unseenCount, $visitMark, markSeen } from '../last-visit'
import { useProductText } from '../messages'

import { isRuntimeNotice, systemEventId } from './events'

interface Dated {
  content?: unknown
  createdAt?: Date
  role?: string
}

const at = (message: Dated | undefined): number => message?.createdAt?.getTime() ?? 0

function textOf(message: Dated): string {
  const first = Array.isArray(message.content) ? (message.content[0] as { text?: unknown } | undefined) : undefined

  return typeof first?.text === 'string' ? first.text : ''
}

/** True for a message the boss typed: on their side, and neither an event the system delivered nor the runtime's notice. */
const fromBoss = (message: Dated) =>
  message.role === 'user' && systemEventId(textOf(message)) === null && !isRuntimeNotice(textOf(message))

/**
 * What she has written after `since` (ms), counting back from the newest
 * message to the latest one the boss wrote; `bossSpoke` when the boss wrote
 * something after `since` (from the workbench or their phone).
 */
export function saidSince(messages: readonly Dated[], since: number): { bossSpoke: boolean; said: number } {
  let said = 0

  for (let index = messages.length - 1; index >= 0 && at(messages[index]) > since; index--) {
    if (fromBoss(messages[index]!)) {
      return { bossSpoke: true, said }
    }

    if (messages[index]!.role === 'assistant') {
      said += 1
    }
  }

  return { bossSpoke: false, said }
}

/**
 * Drawn above the row that holds the first message after the mark. Messages
 * run oldest to newest, so that is the one whose predecessor is not after it.
 */
export function SinceLastVisit({ indices }: { indices: readonly number[] }) {
  const text = useProductText()
  const mark = useStore($visitMark)
  const ref = useRef<HTMLDivElement | null>(null)

  const here = useAuiState(state => {
    if (mark === null) {
      return false
    }

    const messages = state.thread.messages as readonly Dated[]

    return indices.some(index => index > 0 && at(messages[index]) > mark && at(messages[index - 1]) <= mark)
  })

  // Once the line has been on screen for a moment, the boss has seen where they left off.
  useEffect(() => {
    const node = ref.current

    if (!here || !node) {
      return
    }

    let timer: number | undefined

    const observer = new IntersectionObserver(entries => {
      window.clearTimeout(timer)

      if (entries.some(entry => entry.isIntersecting)) {
        timer = window.setTimeout(markSeen, 2500)
      }
    })

    observer.observe(node)

    return () => {
      window.clearTimeout(timer)
      observer.disconnect()
    }
  }, [here])

  if (!here) {
    return null
  }

  return (
    <div
      className="flex items-center gap-3 py-1 text-[0.6875rem] text-(--ui-text-tertiary)"
      data-product-since-last-visit=""
      ref={ref}
      role="separator"
    >
      <span className="h-px flex-1 bg-(--ui-stroke-tertiary)" />
      <span className="shrink-0">{text.conversation.sinceLastVisit}</span>
      <span className="h-px flex-1 bg-(--ui-stroke-tertiary)" />
    </div>
  )
}

/**
 * Mounted once inside the conversation: counts what she has said since the
 * mark, and treats anything the boss says after it as having caught up; and
 * counts what she has said since the boss looked away, for the browser tab.
 */
export function VisitWatcher() {
  const mark = useStore($visitMark)
  const awaySince = useStore($awaySince)

  // One number in, one number out: negative when the boss has spoken since the mark.
  const count = useAuiState(state => {
    if (mark === null) {
      return 0
    }

    const { bossSpoke, said } = saidSince(state.thread.messages as readonly Dated[], mark)

    return bossSpoke ? -1 : said
  })

  // Her answers to what the boss wrote from their phone while away count too: only what came before it does not.
  const away = useAuiState(state =>
    awaySince === null ? 0 : saidSince(state.thread.messages as readonly Dated[], awaySince).said
  )

  useEffect(() => {
    $awayCount.set(away)
  }, [away])

  useEffect(() => {
    // The boss has said something since: they have caught up, and the line has done its job.
    if (count < 0) {
      $visitMark.set(null)
    }

    $unseenCount.set(Math.max(0, count))
  }, [count, mark])

  return null
}
