import { cva, type VariantProps } from 'class-variance-authority'
import type { ComponentProps } from 'react'
import { cn } from '../../lib/cn'

const button = cva(
  'inline-flex shrink-0 items-center justify-center gap-1.5 rounded-md type-ui whitespace-nowrap transition-[color,background-color,border-color,scale] duration-150 ease-out active:scale-[0.97] motion-reduce:active:scale-100 disabled:pointer-events-none disabled:opacity-45 [&_svg]:shrink-0',
  {
    variants: {
      variant: {
        // At most one of these in a pane. Everything else is secondary or ghost.
        primary: 'bg-brand text-brand-foreground shadow-[inset_0_1px_0_var(--button-edge)] hover:bg-brand-hover',
        secondary: 'border border-line bg-fill text-fg hover:border-line-strong hover:bg-fill-hover',
        ghost: 'text-fg-tertiary hover:bg-surface-3 hover:text-fg',
        danger: 'border border-danger/35 bg-danger/12 text-danger hover:bg-danger/20',
      },
      size: {
        xs: 'h-[22px] px-1.5 type-meta font-ui',
        sm: 'h-[26px] px-2',
        default: 'h-[30px] px-3',
        lg: 'h-[34px] px-3.5',
        icon: 'size-7',
        'icon-xs': 'size-[22px]',
      },
    },
    defaultVariants: { variant: 'primary', size: 'default' },
  },
)

export function Button({ variant, size, className, ...rest }: ComponentProps<'button'> & VariantProps<typeof button>) {
  return <button type="button" className={cn(button({ variant, size }), className)} {...rest} />
}
