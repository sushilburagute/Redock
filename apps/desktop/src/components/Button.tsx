import type { ButtonHTMLAttributes } from 'react'

export function Button({ quiet, className = '', ...rest }: ButtonHTMLAttributes<HTMLButtonElement> & { quiet?: boolean }) {
  const look = quiet
    ? 'border border-edge bg-face text-ink hover:bg-face-alt'
    : 'bg-lit text-lit-ink hover:brightness-110'
  return (
    <button
      type="button"
      className={`rounded-md px-3.5 py-1.5 font-medium transition-[filter] disabled:opacity-50 ${look} ${className}`}
      {...rest}
    />
  )
}
