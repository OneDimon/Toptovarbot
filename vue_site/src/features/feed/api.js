import { apiClient } from '../../shared/api/client'

export async function fetchProductFeed(params = {}) {
  const { data } = await apiClient.get('/api/v1/products/feed', { params })
  return data
}
