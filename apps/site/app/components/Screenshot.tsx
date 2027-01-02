/** A picture of the app, made by pictures.mjs. Phones get the part beside the sidebar, large enough to read. */
export function Screenshot({ name, alt, className = '' }: { name: string; alt: string; className?: string }) {
  return <img src={`/pictures/${name}.webp`} alt={alt} width={2720} height={1720} loading="lazy" decoding="async" className={`rounded-lg max-sm:aspect-[9/10] max-sm:object-cover max-sm:object-[38%] sm:h-auto outline outline-line-strong ${className}`} />
}
