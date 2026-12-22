import { useState } from 'react'
import { Button } from '@/components/ui/button'
import {
  Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DialogTrigger,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { STATUSES, useAddOverride, type NewOverride, type Override } from '@/lib/api'
import { STATUS_INFO } from '@/lib/format'

const ACTIONS: { action: Override['action']; label: string; help: string }[] = [
  { action: 'dismiss', label: 'Dismiss', help: 'Hide it from Needs attention. The status stays as computed.' },
  { action: 'not_applicable', label: 'Not applicable', help: 'It has no foreign dialogue, so nothing is needed.' },
  { action: 'force_status', label: 'Set status', help: 'The detection is wrong. Use this status instead.' },
  { action: 'set_language', label: 'Set main language', help: 'The audio language tag is missing or wrong.' },
]
const REASONS = ['No foreign dialogue', "Don't care", 'Wrong detection']
const field =
  'h-8 w-full rounded-lg border border-input bg-background px-2.5 text-sm outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50'

/** Dismiss or override a title or a file. */
export function Decide({ target, name, size = 'default' }: {
  target: Pick<NewOverride, 'title_id' | 'file_id'>
  name: string
  size?: 'default' | 'sm'
}) {
  const [open, setOpen] = useState(false)
  const [action, setAction] = useState<Override['action']>('dismiss')
  const [status, setStatus] = useState<string>('OK_TAGGED')
  const [language, setLanguage] = useState('')
  const [reason, setReason] = useState('')
  const add = useAddOverride()

  const save = (event: React.FormEvent) => {
    event.preventDefault()
    const value =
      action === 'force_status' ? status : action === 'set_language' ? language : undefined
    add.mutate(
      { ...target, action, value, reason: reason || undefined },
      { onSuccess: () => { setOpen(false); setReason('') } },
    )
  }

  return (
    <Dialog open={open} onOpenChange={(next) => { setOpen(next); add.reset() }}>
      <DialogTrigger render={<Button variant="outline" size={size} aria-label={`Decide on ${name}`} />}>
        Decide…
      </DialogTrigger>
      <DialogContent>
        <form onSubmit={save} className="grid gap-4">
          <DialogHeader>
            <DialogTitle className="break-words">{name}</DialogTitle>
            <DialogDescription>
              {target.title_id ? 'Applies to every file of this title, including new ones.' : 'Applies to this file only.'}{' '}
              Rescans never undo it.
            </DialogDescription>
          </DialogHeader>
          <fieldset className="grid gap-2">
            <legend className="sr-only">Decision</legend>
            {ACTIONS.map((a) => (
              <label key={a.action} className="flex cursor-pointer gap-3 rounded-lg border p-3 has-checked:border-foreground">
                <input
                  type="radio" name="action" className="mt-1 accent-foreground"
                  checked={action === a.action} onChange={() => setAction(a.action)}
                />
                <span className="text-sm">
                  <span className="font-medium">{a.label}</span>
                  <span className="block text-muted-foreground">{a.help}</span>
                </span>
              </label>
            ))}
          </fieldset>
          {action === 'force_status' && (
            <div className="grid gap-1.5">
              <Label htmlFor="status">Status</Label>
              <select id="status" className={field} value={status} onChange={(e) => setStatus(e.target.value)}>
                {STATUSES.map((s) => <option key={s} value={s}>{STATUS_INFO[s].label}</option>)}
              </select>
            </div>
          )}
          {action === 'set_language' && (
            <div className="grid gap-1.5">
              <Label htmlFor="language">Language code</Label>
              <Input id="language" required placeholder="en" value={language} onChange={(e) => setLanguage(e.target.value)} />
            </div>
          )}
          <div className="grid gap-1.5">
            <Label htmlFor="reason">Reason (optional)</Label>
            <Input id="reason" list="reasons" maxLength={500} value={reason} onChange={(e) => setReason(e.target.value)} />
            <datalist id="reasons">{REASONS.map((r) => <option key={r} value={r} />)}</datalist>
          </div>
          {add.error && <p role="alert" className="text-sm text-destructive">Not saved: {add.error.message}</p>}
          <DialogFooter>
            <Button type="submit" disabled={add.isPending}>Save</Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
