import { Link } from 'react-router'
import { CONTACT_EMAIL } from './content'
import SiteLayout, { Eyebrow } from './SiteLayout'
import usePageTitle from './usePageTitle'

// TODO(phase1): replace both with a full privacy policy (Australian Privacy Principles) and
// terms of service, checked by a lawyer, before any wholesaler signs up for a paid plan.

function LegalLayout({ title, children }) {
  usePageTitle(title)
  return (
    <SiteLayout>
      <div className="mx-auto max-w-[760px] px-5 py-16 sm:px-8">
        <Eyebrow>Legal</Eyebrow>
        <h1 className="mt-3 text-[38px] tracking-[-0.04em] sm:text-5xl">{title}</h1>
        <div className="mt-8 flex flex-col gap-5 text-[17px] leading-relaxed text-body [&_h2]:mt-4 [&_h2]:text-2xl">{children}</div>
      </div>
    </SiteLayout>
  )
}

const mail = (
  <a href={`mailto:${CONTACT_EMAIL}`} className="font-bold text-primary hover:underline">
    {CONTACT_EMAIL}
  </a>
)

export function PrivacyPage() {
  return (
    <LegalLayout title="Privacy notice">
      <p>Vendoloop is getting ready to launch. Our full privacy policy will be published here before accounts open. Until then, this is how we handle what you send us.</p>
      <h2>What we collect</h2>
      <p>
        When you fill in the{' '}
        <Link to="/start" className="font-bold text-primary hover:underline">
          free trial form
        </Link>
        : your business name, your name, your work email, your phone number if you give it, what you sell, roughly how many customers you have, the plan
        you’re interested in and your message.
      </p>
      <h2>What we use it for</h2>
      <p>Only to contact you about setting up Vendoloop for your business. We don’t sell it, share it with advertisers or add you to a mailing list.</p>
      <h2>Your choices</h2>
      <p>To see, correct or delete what you’ve sent us, or to stop hearing from us, email {mail}.</p>
    </LegalLayout>
  )
}

export function TermsPage() {
  return (
    <LegalLayout title="Terms">
      <p>Vendoloop is getting ready to launch. Our terms of service will be published here before accounts open, and you’ll see them before you start a paid plan.</p>
      <p>Sending the free trial form doesn’t commit you to anything.</p>
      <p>Questions? Email {mail}.</p>
    </LegalLayout>
  )
}
