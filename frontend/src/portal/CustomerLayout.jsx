import PoweredBy from '../shared/components/PoweredBy'
import PortalHeader from './PortalHeader'

// The frame for every signed-in customer page: header with the menu, the page, the footer.
export default function CustomerLayout({ children }) {
  return (
    <div className="flex min-h-dvh flex-col bg-canvas">
      <PortalHeader />
      <main id="main" className="mx-auto w-full max-w-6xl flex-1 px-4 py-8 sm:px-6">
        {children}
      </main>
      <footer className="flex justify-center border-t border-line bg-white py-6">
        <PoweredBy />
      </footer>
    </div>
  )
}
