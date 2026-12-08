import PoweredBy from '../shared/components/PoweredBy'
import PortalHeader from './PortalHeader'

// The frame for every signed-in customer page: header with the menu, the page, the footer.
// `wide` gives pages with side panels (the catalogue) more room on big screens.
export default function CustomerLayout({ children, wide = false, preview = false }) {
  return (
    <div className="flex min-h-dvh flex-col bg-canvas">
      <PortalHeader wide={wide} preview={preview} />
      <main id="main" className={`mx-auto w-full flex-1 px-4 py-8 sm:px-6 ${wide ? 'max-w-[1360px]' : 'max-w-6xl'}`}>
        {children}
      </main>
      <footer className="flex justify-center border-t border-line bg-white py-6">
        <PoweredBy />
      </footer>
    </div>
  )
}
