/** A section's heading. On wide screens the second line steps in from the first. */
export function Heading({ id, lines: [first, second], className = '' }: { id?: string; lines: [string, string]; className?: string }) {
  return (
    <h2 id={id} className={`type-heading ${className}`}>
      <span className="block">{first} </span>
      <span className="block sm:pl-[0.75em]">{second}</span>
    </h2>
  )
}
