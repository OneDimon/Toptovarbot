import { computed, reactive, ref } from 'vue'
import { LOCATION_PRESETS, getLocationBranch, resolveLocationPreset } from '../../shared/locationBranches'
import { saveLoaderSettings } from '../../shared/roleSettings'

export function useLoaderSettingsForm(props, emit) {
  const selectedPreset = ref('р-к Садовод')
  const customPlaceName = ref('')
  const branch = computed(() => getLocationBranch(selectedPreset.value))

  const draft = reactive({
    sector: '',
    building: '',
    floar: '',
    address: ''
  })
  const linesInput = ref('')
  const saving = ref(false)
  const saveError = ref('')
  const saved = ref(false)

  function showLocation(location) {
    const rawName = location?.name_of_place || ''
    const preset = resolveLocationPreset(rawName)
    selectedPreset.value = preset
    customPlaceName.value = preset === 'Свой вариант' && rawName !== 'Свой вариант' ? rawName : ''
    draft.sector = location?.sector || ''
    draft.building = location?.building || ''
    draft.floar = location?.floar || ''
    draft.address = location?.address || ''
    linesInput.value = location?.lines?.join(', ') || ''
  }

  function onPresetChange() {
    if (branch.value === 'sadovod') {
      draft.address = ''
    } else if (branch.value === 'building') {
      draft.sector = ''
      draft.address = ''
    } else {
      draft.sector = ''
      draft.building = ''
      draft.floar = ''
      linesInput.value = ''
    }
  }

  async function save() {
    if (saving.value) return
    saveError.value = ''
    saved.value = false

    const isMarket = branch.value === 'sadovod' || branch.value === 'building'
    const lines = isMarket
      ? [...new Set(linesInput.value.split(',').map(line => line.trim()).filter(Boolean))]
      : []
    if (isMarket && (!lines.length || lines.some(line => !/^\d+$/.test(line)))) {
      saveError.value = 'Рабочие ряды указываются целыми неотрицательными числами.'
      return
    }

    const nameOfPlace =
      selectedPreset.value === 'Свой вариант'
        ? (customPlaceName.value || 'Свой вариант')
        : selectedPreset.value

    const payload = {
      name_of_place: nameOfPlace,
      sector: branch.value === 'sadovod' ? draft.sector : null,
      building: isMarket ? (draft.building || null) : null,
      floar: isMarket ? draft.floar : null,
      address: branch.value === 'custom' ? draft.address : null,
      lines
    }

    saving.value = true
    try {
      const updated = await saveLoaderSettings(payload)
      showLocation(updated.loader.location)
      saved.value = true
      emit('saved')
    } catch (error) {
      saveError.value = error.normalized?.message || 'Не удалось сохранить локацию грузчика'
    } finally {
      saving.value = false
    }
  }

  showLocation(props.initialLocation)

  return {
    LOCATION_PRESETS,
    selectedPreset,
    customPlaceName,
    branch,
    draft,
    linesInput,
    saving,
    saveError,
    saved,
    onPresetChange,
    save
  }
}
