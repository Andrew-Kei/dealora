import { Badge } from '@/components/ui/badge'
import { RowButton } from '@/components/ui/row-button'
import { storedList } from '@/plugins/dealora/api'

import { useEmail } from '../api'
import { when } from '../format'
import { fill, label, useProductText } from '../messages'
import { Quiet, useNow } from '../parts'
import { EmailRow } from '../right-panel/emails-tab'

import { DetailError, DetailHeader, DetailLoading, DetailSection, Fields, Verbatim } from './parts'
import { pushDetail } from './store'

/** "Name <address>", or the address alone. */
export function addressLine(address: string, name?: null | string): string {
  return name ? `${name} <${address}>` : address
}

/** One email as it is stored, its headers and attachments, and everything exchanged with the same customer. */
export function EmailDetail({ canGoBack, id }: { canGoBack: boolean; id: number }) {
  const text = useProductText()
  const now = useNow()
  const { data, isError, refetch } = useEmail(id)

  if (!data) {
    return (
      <>
        <DetailHeader canGoBack={canGoBack}>{text.tabs.emails}</DetailHeader>
        {isError ? <DetailError onRetry={() => void refetch()} /> : <DetailLoading />}
      </>
    )
  }

  const { company, email, thread } = data
  const incoming = email.direction === 'in'

  const attachments = storedList<{ filename?: string }>(email.attachments)
    .map(item => item.filename)
    .filter(Boolean)

  const outcome = !incoming && email.status !== 'sent' ? label(text.email.statuses, email.status) : null

  return (
    <>
      <DetailHeader
        canGoBack={canGoBack}
        meta={
          <>
            <Badge variant={incoming ? 'default' : 'muted'}>{incoming ? text.emails.in : text.emails.out}</Badge>
            {outcome ? <Badge variant="warn">{outcome}</Badge> : null}
            <span>{label(text.emailKind, email.kind)}</span>
            {email.sent_by === 'owner' ? <span>{text.email.byOwner}</span> : null}
            <span>{when(text, email.created_at, now)}</span>
          </>
        }
      >
        {email.subject}
      </DetailHeader>
      <div className="min-h-0 flex-1 divide-y divide-(--ui-stroke-tertiary) overflow-y-auto">
        <section className="px-4 py-3.5">
          <Fields
            rows={[
              [text.email.from, addressLine(email.from_addr, email.from_name)],
              [text.email.to, addressLine(email.to_addr, email.to_name)],
              [text.email.cc, storedList<string>(email.cc).join(', ')],
              [text.email.replyTo, email.reply_to && email.reply_to !== email.from_addr ? email.reply_to : null],
              [text.email.time, when(text, email.created_at, now)],
              [text.email.status, outcome],
              [text.email.error, outcome ? email.error : null],
              [
                text.email.customer,
                company ? (
                  <RowButton
                    className="text-left underline decoration-current/25 underline-offset-2 hover:decoration-current"
                    onClick={() => pushDetail({ kind: 'customer', id: company.id })}
                  >
                    {company.name}
                  </RowButton>
                ) : null
              ],
              [text.email.intent, email.intent ? label(text.intent, email.intent) : null]
            ]}
          />
          <Verbatim className="mt-4">{email.body}</Verbatim>
        </section>
        {attachments.length > 0 ? (
          <DetailSection meta={attachments.length} title={text.email.attachments}>
            <Verbatim>{attachments.join('\n')}</Verbatim>
            <Quiet className="mt-2 px-0 py-0">{text.email.attachmentsNote}</Quiet>
          </DetailSection>
        ) : null}
        <DetailSection meta={fill(text.email.threadCount, { n: thread.length })} title={text.email.thread}>
          <div className="-mx-2">
            {thread.map(message => (
              <EmailRow
                current={message.id === email.id}
                email={message}
                key={message.id}
                now={now}
                onOpen={() => pushDetail({ kind: 'email', id: message.id })}
                showCompany={false}
              />
            ))}
          </div>
        </DetailSection>
        {email.headers ? (
          <DetailSection title={text.email.headers}>
            <Verbatim className="font-mono text-[0.75rem] text-(--ui-text-secondary)">{email.headers}</Verbatim>
          </DetailSection>
        ) : null}
      </div>
    </>
  )
}
