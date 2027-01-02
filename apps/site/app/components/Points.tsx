/** What a feature does, each a name and one line. */
export function Points({ points, className = '' }: { points: [string, string][]; className?: string }) {
  return (
    <dl className={`grid gap-y-6 ${className}`}>
      {points.map(([name, text]) => (
        <div key={name}>
          <dt className="type-term">{name}</dt>
          <dd className="mt-1 max-w-[44ch] leading-6 text-pretty text-fg-tertiary">{text}</dd>
        </div>
      ))}
    </dl>
  )
}
