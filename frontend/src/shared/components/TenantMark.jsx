// The wholesaler's logo, or their initials in their brand colour when they haven't added one.
export default function TenantMark({ tenant, size = 'md' }) {
  const box = { sm: 'size-9 text-sm', md: 'size-10 text-base', lg: 'size-14 text-xl' }[size]
  if (tenant.logo_url) {
    // White backing so dark logos still show on the charcoal sidebar and hero.
    return <img src={tenant.logo_url} alt={tenant.name} className={`${box} shrink-0 rounded-xl bg-white object-contain p-0.5`} />
  }
  const initials = tenant.name
    .split(/\s+/)
    .slice(0, 2)
    .map((word) => word[0])
    .join('')
    .toUpperCase()
  return (
    <span
      aria-hidden="true"
      className={`${box} inline-flex shrink-0 items-center justify-center rounded-xl bg-primary font-extrabold text-white`}
    >
      {initials}
    </span>
  )
}
