import NamedItemsPage from '../NamedItemsPage'

const count = (n, one, many) => `${n} ${n === 1 ? one : many}`

export default function CafeTypesPage() {
  return (
    <NamedItemsPage
      eyebrow="Customers & pricing"
      title="Customer types"
      intro="What kind of business each customer is, e.g. Customer, Restaurant, Hotel, Coffee cart. Use it to filter and export your customer list. It doesn’t change prices: customer groups do that."
      path="accounts/activities"
      noun="customer type"
      example="e.g. Customer, Restaurant, Hotel, Coffee cart"
      emptyText="Make the types you sell to, then set each customer’s type on its page."
      usage={(t) => count(t.customer_count, 'customer', 'customers')}
      inUse={(t) => t.customer_count > 0}
      inUseText={(t) => `${count(t.customer_count, 'customer has', 'customers have')} this type. Change their type on each customer’s page first, or rename it instead.`}
    />
  )
}
