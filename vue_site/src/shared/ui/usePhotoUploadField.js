import { ref } from 'vue'

export function usePhotoUploadField(emit) {
  const inputRef = ref(null)

  function reset() {
    if (inputRef.value) inputRef.value.value = ''
  }

  function clear() {
    reset()
    emit('clear')
  }

  function onChange(event) {
    const file = event.target.files?.[0]
    if (!file) return
    if (file.size > 10 * 1024 * 1024 || !['image/jpeg', 'image/png', 'image/webp'].includes(file.type)) {
      reset()
      emit('error', 'Выберите фото JPEG, PNG или WebP размером до 10 МБ.')
      return
    }
    emit('select', file)
  }

  return {
    inputRef,
    reset,
    clear,
    onChange
  }
}
