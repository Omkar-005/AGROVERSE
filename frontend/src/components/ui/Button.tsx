import { Link, type LinkProps } from 'react-router-dom'
import { Icon, type IconName } from './Icon'

type Variant = 'primary' | 'accent' | 'secondary' | 'ghost' | 'danger'
const CLS: Record<Variant, string> = {
  primary: '',
  accent: 'btn-accent',
  secondary: 'btn-outline',
  ghost: 'btn-ghost',
  danger: 'btn-danger',
}

interface Common {
  variant?: Variant
  icon?: IconName
  block?: boolean
  className?: string
}

export function Button({
  variant = 'primary', icon, block, loading, className = '', children, ...rest
}: Common & { loading?: boolean } & React.ButtonHTMLAttributes<HTMLButtonElement>) {
  return (
    <button
      type="button"
      {...rest}
      disabled={rest.disabled || loading}
      aria-busy={loading || undefined}
      className={`btn ${CLS[variant]} ${block ? 'w-full' : ''} ${className}`}
    >
      {loading ? <Icon name="refresh" className="animate-spin" /> : icon && <Icon name={icon} />}
      <span className="min-w-0 text-center">{children}</span>
    </button>
  )
}

export function LinkButton({
  variant = 'primary', icon, block, className = '', children, ...rest
}: Common & LinkProps) {
  return (
    <Link {...rest} className={`btn ${CLS[variant]} ${block ? 'w-full' : ''} ${className}`}>
      {icon && <Icon name={icon} />}
      <span className="min-w-0 text-center">{children}</span>
    </Link>
  )
}
