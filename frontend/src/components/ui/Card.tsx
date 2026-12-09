export function Card({
  as: Tag = 'div', className = '', children, ...rest
}: { as?: 'div' | 'section' | 'li' | 'article'; className?: string; children: React.ReactNode } & React.HTMLAttributes<HTMLElement>) {
  return <Tag {...rest} className={`card enter ${className}`}>{children}</Tag>
}
