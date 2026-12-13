// What reaches the employee's conversation without the boss typing it: an
// event the system delivered, a result a piece of handed-out work brought
// back, a message the boss slipped in while she was busy. The stored text was
// written for her; the boss is shown one line saying what it was.

import { useQuery } from '@tanstack/react-query'

import { call, EMPLOYEE_PROFILE } from '../api'
import type { ProductText } from '../messages'

export type EventLabel = keyof ProductText['event']

// The ten kinds the system sends, folded into the seven things the boss is told.
const EVENT_LABEL: Record<string, EventLabel> = {
  reply: 'reply',
  agenda_due: 'followUp',
  decision_due: 'followUp',
  worker_problem: 'blocked',
  daily_review: 'dailyReview',
  boss_followup: 'boss',
  steer_resume: 'boss',
  idle: 'routine',
  missing_next_step: 'routine',
  prospects_low: 'routine',
  onboarding: 'routine'
}

export function eventLabel(kind: null | string | undefined): EventLabel {
  return EVENT_LABEL[kind ?? ''] ?? 'routine'
}

const EVENT_HEADER = /^\s*【事件 #(\d+)｜([^】]*)】/

// The label the backend writes in an event's header, back to its kind: the
// line can say what the event was before (or without) asking the backend.
const HEADER_KIND: Record<string, string> = {
  接着做: 'steer_resume',
  回答老板: 'boss_followup',
  接手盘点: 'onboarding',
  客户回信: 'reply',
  '子 agent 出问题': 'worker_problem',
  请示到期: 'decision_due',
  日程到点: 'agenda_due',
  公司缺下一步: 'missing_next_step',
  客户不够: 'prospects_low',
  每日复盘: 'daily_review',
  空闲: 'idle'
}

const JOB_ID = /\bt_[0-9a-f]{8}\b/
const STEER = /^\s*\[OUT-OF-BAND USER MESSAGE[^\]]*\]\s*\n?([\s\S]*?)\n?\s*\[\/OUT-OF-BAND USER MESSAGE\]\s*$/

/** The number of the system event this text delivers; null for anything else. */
export function systemEventId(text: string): null | number {
  const match = EVENT_HEADER.exec(text)

  return match ? Number(match[1]) : null
}

/** The kind of the system event this text delivers, read from its header; null when unknown. */
export function systemEventKind(text: string): null | string {
  return HEADER_KIND[EVENT_HEADER.exec(text)?.[2]?.trim() ?? ''] ?? null
}

/** The job a returned result belongs to, when the text names one. */
export function resultJobId(text: string): null | string {
  return JOB_ID.exec(text)?.[0] ?? null
}

// The boss wrote from their phone (Telegram or WhatsApp): the backend's header, a retry note and the line
// telling her where her answer goes surround the words (plugin inbox.render).
const PHONE =
  /^\s*【老板(?:在 [^】]+ 上)?说】\n(?:（这条事件上次没处理完[^\n]*\n)?([\s\S]*?)(?:\n（你这一轮最后的回复会原样发到老板的 [^\n]*）)?\s*$/

/** What the boss typed: from a message delivered to her mid-task or from their phone; otherwise the text itself. */
export function bossWords(text: string): string {
  return PHONE.exec(text)?.[1]?.trim() ?? STEER.exec(text)?.[1]?.trim() ?? text
}

// The runtime's own notice that handed-out work came back (or one piece of it failed). It is
// delivered on the boss's side of the conversation and, once a long conversation was compacted,
// without the type that marks it as a notice: its opening words tell it apart. Pieces that finish
// together come as one notice, under a line saying how many there are.
const RUNTIME_NOTICE =
  /^\s*(?:\[ASYNC DELEGATION (?:BATCH COMPLETE|COMPLETE|TASK FAILED)\b|A background fan-out unit you dispatched\b|\[IMPORTANT: \d+ background subagent delegations completed\b)/

/** True for the runtime's notice that handed-out work came back, which the boss never wrote. */
export function isRuntimeNotice(text: string): boolean {
  return RUNTIME_NOTICE.test(text)
}

export interface EventInfo {
  kind: string
  created_at: string
  /** When it reached her (a routine event can wait days in the queue); null until then. */
  delivered_at?: null | string
  company: { id: number; name: string } | null
}

/** Kind and customer of one delivered event. An event never changes once delivered. */
export const useEventInfo = (id: null | number) =>
  useQuery({
    enabled: id !== null,
    queryKey: ['dealora-product', EMPLOYEE_PROFILE, 'event', id],
    queryFn: () =>
      call<{ events: Record<string, EventInfo> }>('events', { ids: [id] }).then(r => r.events[String(id)] ?? null),
    retry: false,
    staleTime: Infinity
  })
