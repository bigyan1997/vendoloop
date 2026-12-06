// Vendoloop's own site (root domain). Placeholder until the marketing site is built.
// TODO(phase1): homepage, pricing, signup (see the design canvas).
export default function HomePage() {
  return (
    <main className="min-h-dvh bg-ink px-6 py-24 text-on-dark">
      <div className="mx-auto max-w-3xl">
        <img
          src="/brand/svg/vendoloop-logo-horizontal-on-dark.svg"
          alt="Vendoloop"
          className="mb-12 h-10 w-auto"
        />
        <p className="text-xs font-bold uppercase tracking-[0.15em] text-flame">
          Wholesale ordering platform
        </p>
        <h1 className="mt-4 text-5xl text-white sm:text-6xl">
          Wholesale ordering, on a <span className="text-flame">loop</span>.
        </h1>
        <p className="mt-6 text-lg">Coming soon.</p>
      </div>
    </main>
  )
}
