export function Bar({ value, label }: { value: number | null; label: string }) {
  return (
    <div
      role="progressbar" aria-label={label} aria-valuemin={0} aria-valuemax={100}
      aria-valuenow={value === null ? undefined : Math.round(value)}
      className="h-1.5 overflow-hidden rounded-full bg-muted"
    >
      <div
        className={value === null ? 'h-full w-1/4 animate-pulse bg-foreground' : 'h-full bg-foreground transition-[width]'}
        style={value === null ? undefined : { width: `${value}%` }}
      />
    </div>
  )
}
