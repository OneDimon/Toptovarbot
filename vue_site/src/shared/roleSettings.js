import { apiClient } from './api/client'

export const roleDefinitions = [
  { id: 'buyer', label: 'Покупатель' },
  { id: 'seller', label: 'Продавец' },
  { id: 'loader', label: 'Грузчик' }
]

const fieldLabels = {
  city: 'Город',
  name_of_place: 'Рынок или место работы',
  sector: 'Сектор',
  building: 'Здание',
  floar: 'Этаж',
  line: 'Ряд или место',
  lines: 'Рабочие ряды',
  place: 'Место',
  address: 'Адрес',
  location_photo: 'Фото торговой точки',
  organization: 'Организация',
  contacts: 'Хотя бы один корректный контакт продавца',
  offerta: 'Согласие с условиями оферты',
  tfone: 'Подтверждённый телефон'
}

export function describeMissingField(field) {
  return fieldLabels[field] || field
}

export async function getRoleSettings() {
  const { data } = await apiClient.get('/api/v1/me/roles')
  return data
}

export async function saveLoaderSettings(payload) {
  const { data } = await apiClient.put('/api/v1/me/roles/loader', payload)
  return data
}
