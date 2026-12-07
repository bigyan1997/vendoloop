// White-label rule: on a wholesaler's site Vendoloop shows only as this small line.
export default function PoweredBy({ dark = false }) {
  return (
    <p className={`text-xs font-semibold ${dark ? 'text-on-dark' : 'text-muted'}`}>
      Powered by{' '}
      <span className={`font-extrabold tracking-[0.06em] ${dark ? 'text-white' : 'text-ink'}`}>
        VENDO<span className={dark ? 'text-flame' : 'text-primary'}>LOOP</span>
      </span>
    </p>
  )
}
