// Words and data for Vendoloop's own website, in one place so they're easy to change.
//
// Honesty rule: no made-up testimonials, customer logos or stats.
// `soon: true` shows an "On the way" tag on something not built yet. Remove it as each
// feature ships.

// TODO(phase1): confirm once the domain is registered and the mailbox exists.
export const CONTACT_EMAIL = 'hello@vendoloop.com.au'

export const BUILT_FOR = ['Bakery distributors', 'Coffee roasters', 'Produce wholesalers', 'Dairy & chilled', 'Beverage suppliers']

// The hero's product preview (an illustration of a customer's ordering screen).
export const PREVIEW_LINES = [
  { name: 'Sourdough loaf, white', meta: 'Open · changes close 2:00 pm', qty: 12 },
  { name: 'Butter croissant · box 12', meta: 'Open · changes close 2:00 pm', qty: 4 },
  { name: 'Banana bread slab', meta: 'Locked · 3 days notice', qty: 1, locked: true },
  { name: 'Almond croissant · box 6', meta: 'Open · changes close 2:00 pm', qty: 2 },
]

// "Before and after": how ordering works today, and with Vendoloop.
export const BEFORE = [
  'Orders arrive by text, email, voicemail and the odd napkin',
  'Someone retypes every order into a spreadsheet at night',
  'A customer changes their order after you’ve already packed it',
  'Every customer has different prices, and you have to remember them',
  'Calls asking “what did we order last week?”',
]
export const AFTER = [
  'Every customer orders from one page, on their phone or laptop',
  'Orders land in one list, grouped by delivery day',
  'Each product locks at its own cutoff, automatically',
  'Every customer sees only their own prices and deals',
  'Customers see their own order history, any time',
]

// Feature tabs with real screenshots (demo data: a made-up wholesaler, Harbour Provisions).
// Screenshots live in public/marketing/. Retake them when these screens change.
export const SHOWCASE = [
  {
    id: 'portal',
    tab: 'Ordering page',
    title: 'Your own ordering page, with your name on it.',
    text: 'Your customers sign in and see your products with their own prices. No app to install, and nobody else’s prices.',
    points: ['Your logo and brand colour', 'Quantity deals shown up front', 'Hide products from some customers'],
    image: '/marketing/portal.webp',
    alt: 'A customer’s product list on Harbour Provisions’ ordering page, with their prices and quantity deals',
  },
  {
    id: 'cutoffs',
    tab: 'Delivery days & cutoffs',
    title: 'Cutoffs that enforce themselves.',
    text: 'Customers pick one of your delivery days. Each product has its own cutoff, so a product that needs two days’ notice can’t sneak in late.',
    points: ['Your delivery days only', 'Too-late products flagged before they order', 'Minimum order per delivery day'],
    image: '/marketing/cart.webp',
    alt: 'The cart: delivery day picker, per-product cutoff time and the minimum order reached',
  },
  {
    id: 'orders',
    tab: 'Orders',
    title: 'Tomorrow’s orders, already in one list.',
    text: 'Every order lands by delivery day, with totals. Change anything for a customer, and late changes are flagged so nothing slips through.',
    points: ['Today, tomorrow and upcoming at a glance', 'Late changes flagged', 'Export to a spreadsheet'],
    image: '/marketing/orders.webp',
    alt: 'The wholesaler’s orders list grouped by delivery day, with order totals',
  },
  {
    id: 'prices',
    tab: 'Prices',
    title: 'Every customer’s price, without the cheat sheet.',
    text: 'Price lists with quantity breaks, group discounts and one-off prices for a single customer. The right price is worked out for every order.',
    points: ['Price lists and quantity breaks', 'Group discounts, e.g. hotels', 'One-off prices for one customer'],
    image: '/marketing/prices.webp',
    alt: 'A price list with list prices and quantity breaks next to the base prices',
  },
  {
    id: 'customers',
    tab: 'Customers',
    title: 'Every customer, and everything about them.',
    text: 'Approve trade applications, see each customer’s orders, give them their own minimum and payment terms, or pause ordering when invoices are overdue.',
    points: ['Approve new trade accounts', 'Own terms and minimum per customer', 'Order for them while they’re on the phone'],
    image: '/marketing/customers.webp',
    alt: 'One customer’s page: business details, pricing and their latest orders',
  },
]

export const FEATURES = [
  {
    title: 'Standing orders & cutoffs',
    text: 'Customers set a weekly order once. Each product locks at its own cutoff, so late changes never surprise your suppliers.',
  },
  {
    title: 'Email or file to cart',
    text: 'Forward an Excel, PDF or Word order list. Vendoloop matches every line to your catalogue for a quick check.',
    soon: true,
  },
  {
    title: 'Prices per customer',
    text: 'Price lists, quantity breaks and one-off deals. Every customer sees only their own prices and products.',
  },
  {
    title: 'Supplier production lists',
    text: 'The moment cutoff hits, each supplier gets exact totals for the next delivery. No more tallying spreadsheets at night.',
    soon: true,
  },
  {
    title: 'Delivery & route sync',
    text: 'Zones and delivery days per postcode. Push runs to OptimoRoute, give couriers a login, and send customers their ETA.',
    soon: true,
  },
  {
    title: 'Sales rep app',
    text: 'Visit plans, check-ins, notes and samples, all linked to real order history, so reps know what to say.',
    soon: true,
  },
]

// The delivery loop. `tone` picks the step number's colours.
export const STEPS = [
  { when: 'Day one', title: 'Import & invite', text: 'Upload products, prices and customers from a spreadsheet. Invite your customers by email.', tone: 'ink' },
  { when: 'Any time', title: 'Customers order', text: 'From their own ordering page on a phone or laptop, with their prices and your delivery days.', tone: 'ink' },
  { when: 'At cutoff', title: 'Everything locks', text: 'Quantities lock per product. Your team sees tomorrow’s orders, and suppliers get their totals.', tone: 'primary' },
  { when: 'Next morning', title: 'Delivered', text: 'Vans go out with the run sheet, orders are marked delivered, and the loop starts again.', tone: 'sun' },
]

// The sales band's preview (an illustration of the at-risk report).
export const AT_RISK = [
  { cafe: 'Grind & Co', signal: 'Croissants down 30%' },
  { cafe: 'Kiosk 22', signal: 'No order in 16 days' },
  { cafe: 'The Daily Cup', signal: 'Paused standing order' },
]

export const INTEGRATIONS = [
  { name: 'Excel & CSV', what: 'Import your catalogue and customers' },
  { name: 'Xero', what: 'Invoices, payments, overdue balances', soon: true },
  { name: 'OptimoRoute', what: 'Route planning, ETAs, proof of delivery', soon: true },
  { name: 'Stripe', what: 'Card payments from your customers', soon: true },
  { name: 'Email inbox', what: 'Orders sent by email become carts', soon: true },
  { name: 'Webhooks & API', what: 'Connect anything else', soon: true },
]

// Plans: must match "Plans and prices" in docs/modules/marketing.md (AUD a month, ex GST).
export const PLANS = [
  {
    id: 'starter',
    name: 'Starter',
    for: 'Small suppliers getting off phone and email orders',
    price: 99,
    cta: 'Start free trial',
    items: [
      'Up to 30 customers',
      '300 products · 2 price lists',
      '1 admin user',
      'Ordering portal with your branding',
      'Standing orders with cutoffs',
      'Landing page if you have no website',
      'Run sheets + OptimoRoute CSV export',
    ],
  },
  {
    id: 'growth',
    name: 'Growth',
    for: 'Growing distributors with reps and couriers',
    price: 249,
    cta: 'Start free trial',
    popular: true,
    items: [
      'Up to 150 customers',
      '2,000 products · 10 price lists',
      '5 admin users · 2 sales reps',
      'Custom domain + Xero sync',
      'Email/file to cart (Excel & CSV)',
      'Supplier production lists',
      'OptimoRoute push sync + courier login',
    ],
  },
  {
    id: 'pro',
    name: 'Pro',
    for: 'Distributors running their own fleet',
    price: 449,
    cta: 'Talk to us',
    demo: true,
    items: [
      'Unlimited customers & products',
      '15 admin users · 10 sales reps',
      'AI reading of PDF, Word & emails',
      'OptimoRoute two-way sync & customer ETAs',
      'Driver app with proof of delivery',
      'Outgoing webhooks & API',
      'Priority support',
    ],
  },
]

// The full comparison. true = included, false = not included, text = the detail.
export const COMPARE = [
  { group: 'Limits' },
  { label: 'Customers', values: ['30', '150', 'Unlimited'] },
  { label: 'Products', values: ['300', '2,000', 'Unlimited'] },
  { label: 'Price lists', values: ['2', '10', 'Unlimited'] },
  { label: 'Admin users', values: ['1', '5', '15'] },
  { label: 'Sales reps', values: [false, '2', '10'] },
  { label: 'Orders', values: ['Unlimited', 'Unlimited', 'Unlimited'] },
  { group: 'Ordering' },
  { label: 'Standing orders and cutoffs', values: [true, true, true] },
  { label: 'Ordering portal with your branding', values: [true, true, true] },
  { label: 'Landing page and trade applications', values: [true, true, true] },
  { label: 'Email/file to cart', values: [false, 'Excel & CSV', '+ PDF, Word, AI'] },
  { group: 'Operations' },
  { label: 'Supplier production lists', values: [false, true, true] },
  { label: 'OptimoRoute', values: ['CSV export', 'API push + courier login', 'Two-way sync, ETAs, proof of delivery'] },
  { label: 'Driver app', values: [false, false, true] },
  { group: 'Business' },
  { label: 'Custom domain', values: [false, true, true] },
  { label: 'Xero sync', values: [false, true, true] },
  { label: 'Outgoing webhooks and API', values: [false, false, true] },
  { label: 'Priority support', values: [false, false, true] },
]

export const ADD_ONS = ['Extra sales reps', 'Extra admin users', 'Help with onboarding (we import your products, prices and customers)']

export const FAQ = [
  {
    q: 'Do you charge per order?',
    a: 'No. Every plan has unlimited orders and there are no per-order fees. You pay one flat monthly price.',
  },
  {
    q: 'What happens if I go over a limit?',
    a: 'Nothing gets deleted and your customers keep ordering. You just can’t add more customers, products or users above the limit until you move up a plan.',
  },
  {
    q: 'How does the free trial work?',
    a: 'You get 14 days of Growth, and no card is needed. We’re opening Vendoloop to wholesalers in small groups, so tell us about your business and we’ll set up your account with you.',
  },
  {
    q: 'Are prices in Australian dollars?',
    a: 'Yes. Prices are in AUD a month and don’t include GST, which is added on your invoice.',
  },
  {
    q: 'Do my customers pay anything?',
    a: 'No. Your customers order for free. Only you, the wholesaler, have a plan.',
  },
  {
    q: 'Do my customers need to install an app?',
    a: 'No. They order from your ordering page in any browser, on a phone, tablet or laptop.',
  },
]
