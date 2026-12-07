// Non-component helpers for the customer screens.

export const CAFE_STATUS = {
  approved: { tone: 'success', label: 'Approved' },
  pending: { tone: 'warning', label: 'Waiting for approval' },
  rejected: { tone: 'neutral', label: 'Not approved' },
}

export const STATES = ['NSW', 'VIC', 'QLD', 'WA', 'SA', 'TAS', 'ACT', 'NT'].map((s) => ({ value: s, label: s }))

export const BUSINESS_KEYS = ['business_name', 'abn', 'phone', 'street', 'suburb', 'state', 'postcode']
export const DETAIL_KEYS = [...BUSINESS_KEYS, 'reference_code', 'activity']
