import type {
  ButtonHTMLAttributes,
  CSSProperties,
  HTMLAttributes,
  InputHTMLAttributes,
  ReactNode,
  SelectHTMLAttributes,
} from 'react'

export function cn(...parts: Array<string | false | null | undefined>): string {
  return parts.filter(Boolean).join(' ')
}

type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: 'primary' | 'quiet' | 'vermilion'
}

const buttonVariants: Record<NonNullable<ButtonProps['variant']>, string> = {
  primary: 'border-ink bg-ink text-paper hover:border-vermilion hover:bg-vermilion',
  quiet: 'border-ink bg-transparent text-ink hover:bg-ink hover:text-paper',
  vermilion: 'border-vermilion bg-vermilion text-paper hover:border-ink hover:bg-ink',
}

export function Button({
  variant = 'primary',
  type = 'button',
  className,
  children,
  ...props
}: ButtonProps) {
  return (
    <button
      type={type}
      className={cn(
        'inline-flex items-center justify-center gap-3 border px-6 py-3 font-display text-sm',
        'transition-colors duration-200 disabled:cursor-not-allowed disabled:opacity-50',
        buttonVariants[variant],
        className,
      )}
      {...props}
    >
      {children}
    </button>
  )
}

type FieldProps = {
  label: string
  htmlFor?: string
  hint?: string
  error?: string
  children: ReactNode
}

export function Field({ label, htmlFor, hint, error, children }: FieldProps) {
  return (
    <label htmlFor={htmlFor} className="block">
      <span className="block font-display text-sm">{label}</span>
      <span className="mt-2 block">{children}</span>
      {(error ?? hint) && (
        <span className={cn('mt-2 block text-xs', error ? 'text-vermilion' : 'opacity-60')}>
          {error ?? hint}
        </span>
      )}
    </label>
  )
}

type CardProps = HTMLAttributes<HTMLDivElement> & {
  accent?: 'ink' | 'vermilion' | 'mint'
}

const cardAccents: Record<NonNullable<CardProps['accent']>, string> = {
  ink: 'var(--ink)',
  vermilion: 'var(--vermilion)',
  mint: 'var(--mint)',
}

export function Card({ accent = 'ink', className, style, children, ...props }: CardProps) {
  return (
    <div
      className={cn(
        'group relative border border-ink bg-paper',
        "before:absolute before:inset-x-0 before:top-0 before:h-[3px] before:bg-[var(--card-accent)] before:content-['']",
        className,
      )}
      style={{ '--card-accent': cardAccents[accent], ...style } as CSSProperties}
      {...props}
    >
      {children}
    </div>
  )
}

type PillProps = HTMLAttributes<HTMLSpanElement> & {
  tone?: 'ink' | 'vermilion' | 'mint'
}

const pillTones: Record<NonNullable<PillProps['tone']>, string> = {
  ink: 'border-ink text-ink',
  vermilion: 'border-vermilion text-vermilion',
  mint: 'border-mint text-mint',
}

export function Pill({ tone = 'ink', className, children, ...props }: PillProps) {
  return (
    <span
      className={cn(
        'inline-flex items-center rounded-full border px-3 py-1 font-display text-xs',
        pillTones[tone],
        className,
      )}
      {...props}
    >
      {children}
    </span>
  )
}

/** Accept only CSS hex colours before using API data as an inline style. */
export function safeHex(value: string | null | undefined, fallback = '#101415'): string {
  return value && /^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$/.test(value.trim())
    ? value.trim()
    : fallback
}

type RoleChipProps = {
  name: string
  colour?: string | null
  className?: string
}

/** The role colour always comes from the role record, never from a preset. */
export function RoleChip({ name, colour, className }: RoleChipProps) {
  const hex = safeHex(colour)
  return (
    <span
      className={cn(
        'inline-flex items-center gap-2 rounded-full border px-3 py-1 font-display text-xs',
        className,
      )}
      style={{ color: hex, borderColor: hex, backgroundColor: `${hex}14` }}
    >
      <span aria-hidden="true" className="h-1.5 w-1.5 rounded-full" style={{ backgroundColor: hex }} />
      {name}
    </span>
  )
}

const controlClass =
  'w-full border border-ink bg-paper px-4 py-3 font-body text-sm placeholder:opacity-50 focus:border-vermilion focus:outline-none'

export function Input({ className, ...props }: InputHTMLAttributes<HTMLInputElement>) {
  return <input className={cn(controlClass, className)} {...props} />
}

export function Select({ className, ...props }: SelectHTMLAttributes<HTMLSelectElement>) {
  return <select className={cn(controlClass, className)} {...props} />
}

export function Notice({ tone = 'ink', children }: { tone?: 'ink' | 'vermilion' | 'mint'; children: ReactNode }) {
  return (
    <p
      className={cn(
        'border-l-2 pl-4 text-sm leading-relaxed',
        tone === 'vermilion' ? 'border-vermilion text-vermilion' : tone === 'mint' ? 'border-mint text-mint' : 'border-ink',
      )}
      role={tone === 'vermilion' ? 'alert' : undefined}
    >
      {children}
    </p>
  )
}
