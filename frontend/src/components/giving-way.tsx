import { Gauge } from 'lucide-react'

export function GivingWay() {
  return (
    <p role="status" className="text-sm">
      <Gauge aria-hidden className="mr-1.5 inline size-4 align-text-bottom" />
      <span className="font-medium">Giving way to other programs:</span> the disks are busy, so this is
      slower for now.
    </p>
  )
}
