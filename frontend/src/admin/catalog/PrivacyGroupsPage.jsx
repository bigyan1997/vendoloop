import NamedItemsPage from '../NamedItemsPage'

const count = (n, one, many) => `${n} ${n === 1 ? one : many}`

export default function PrivacyGroupsPage() {
  return (
    <NamedItemsPage
      eyebrow="Catalogue"
      title="Privacy groups"
      intro="Hide some products from most customers. Every product is shown to every customer unless you restrict it to privacy groups on its page; then only customers in one of those groups see it. Add customers to groups on each customer’s page."
      path="catalog/privacy-groups"
      noun="privacy group"
      example="e.g. Hotels, Wagyu customers, Trial products"
      emptyText="You don’t need any unless some products are only for certain customers."
      usage={(g) => `${count(g.product_count, 'restricted product', 'restricted products')} · ${count(g.customer_ids.length, 'customer', 'customers')}`}
      inUse={(g) => g.product_count > 0}
      inUseText={(g) =>
        `${count(g.product_count, 'product is', 'products are')} restricted to this group. Take it off those products first, so they don’t suddenly show to every customer.`
      }
    />
  )
}
