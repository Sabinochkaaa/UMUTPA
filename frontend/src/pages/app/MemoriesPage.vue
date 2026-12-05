<script setup lang="ts">
// «Альбомы и заметки»: родные добавляют фото и рассказы о жизни близкого,
// он листает их у себя в «Мен туралы / Обо мне».
import { computed, onMounted, reactive, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { Camera, ImagePlus, Pencil, Plus, Trash2, X } from 'lucide-vue-next'
import { api, ApiError } from '../../api'
import type { Memory } from '../../api/types'
import { useSession } from '../../stores/session'
import { confirmDialog, haptic } from '../../composables/useTelegram'
import Button from '../../components/ui/Button.vue'
import Chip from '../../components/ui/Chip.vue'
import ErrorText from '../../components/ui/ErrorText.vue'
import Skeleton from '../../components/ui/Skeleton.vue'
import BackHeader from '../../components/people/BackHeader.vue'
import { shrinkImage } from '../../components/people/share'

const { t } = useI18n()
const session = useSession()
const elderName = computed(() => session.family?.elder_name ?? '')

const items = ref<Memory[] | null>(null)
const loadError = ref<string | null>(null)
async function load() {
  loadError.value = null
  try {
    items.value = await api.memories()
  } catch {
    loadError.value = t('more.load_error')
  }
}
onMounted(load)

// Альбомы на языке близкого: он их видит у себя
const DEFAULT_ALBUMS: Record<string, string[]> = {
  kk: ['Отбасы', 'Жастық шақ', 'Жұмыс', 'Үй', 'Мерекелер'],
  ru: ['Семья', 'Молодость', 'Работа', 'Дом', 'Праздники'],
  tr: ['Aile', 'Gençlik', 'İş', 'Ev', 'Bayramlar'],
  en: ['Family', 'Youth', 'Work', 'Home', 'Holidays'],
}
const albums = computed(() => {
  const base = DEFAULT_ALBUMS[session.family?.language ?? 'kk'] ?? DEFAULT_ALBUMS.kk
  const used = (items.value ?? []).map((x) => x.album).filter(Boolean)
  return [...new Set([...used, ...base])]
})
const groups = computed(() => {
  const map = new Map<string, Memory[]>()
  for (const x of items.value ?? []) {
    const k = x.album || t('about.other')
    map.set(k, [...(map.get(k) ?? []), x])
  }
  return [...map.entries()]
})

// форма: новая запись или правка
const open = ref(false)
const editing = ref<Memory | null>(null)
const form = reactive({ album: '', title: '', year: '', text: '', photo_url: null as string | null })
const saving = ref(false)
const photoBusy = ref(false)
const error = ref<string | null>(null)
const fileInput = ref<HTMLInputElement | null>(null)

function start(x: Memory | null = null) {
  editing.value = x
  Object.assign(form, x
    ? { album: x.album, title: x.title, year: x.year ? String(x.year) : '', text: x.text, photo_url: x.photo_url }
    : { album: albums.value[0] ?? '', title: '', year: '', text: '', photo_url: null })
  error.value = null
  open.value = true
  requestAnimationFrame(() => document.getElementById('memory-form')?.scrollIntoView({ behavior: 'smooth', block: 'start' }))
}

async function onPhoto(e: Event) {
  const f = (e.target as HTMLInputElement).files?.[0]
  ;(e.target as HTMLInputElement).value = ''
  if (!f) return
  photoBusy.value = true
  error.value = null
  try {
    form.photo_url = (await api.uploadPhoto(await shrinkImage(f))).url
  } catch {
    error.value = t('error.save')
  } finally {
    photoBusy.value = false
  }
}

const yearNum = computed(() => {
  const y = Number(form.year)
  return form.year.trim() && Number.isInteger(y) && y >= 1900 && y <= 2100 ? y : null
})

async function save() {
  if (!form.photo_url && !form.text.trim() && !form.title.trim()) { error.value = t('about.need'); return }
  saving.value = true
  error.value = null
  const body = { album: form.album.trim(), title: form.title.trim(), text: form.text.trim(), year: yearNum.value, photo_url: form.photo_url }
  try {
    const x = editing.value ? await api.patchMemory(editing.value.id, body) : await api.createMemory(body)
    const list = items.value ?? []
    items.value = editing.value ? list.map((m) => (m.id === x.id ? x : m)) : [...list, x]
    open.value = false
    haptic.success()
  } catch (e) {
    haptic.error()
    error.value = e instanceof ApiError && e.status === 422 ? t('about.need') : t('error.save')
  } finally {
    saving.value = false
  }
}

async function remove(x: Memory) {
  if (!(await confirmDialog(t('about.delete_confirm')))) return
  try {
    await api.deleteMemory(x.id)
    items.value = (items.value ?? []).filter((m) => m.id !== x.id)
    if (editing.value?.id === x.id) open.value = false
  } catch {
    error.value = t('error.save')
  }
}

const inputCls = 'h-14 w-full rounded-full border-[1.5px] border-transparent bg-surface-2 px-5 text-ink placeholder:text-muted field-focus focus:outline-none focus-visible:border-indigo'
</script>

<template>
  <div class="px-5 pt-8 pb-28 lg:px-0 lg:pt-0">
    <BackHeader :title="t('about.cabinet_title', { name: elderName })" fallback="/app/people" />
    <p class="-mt-3 mb-5 text-small text-muted">{{ t('about.cabinet_sub', { name: elderName }) }}</p>

    <Button v-if="!open" block @click="start()"><Plus class="size-5" /> {{ t('about.add') }}</Button>

    <!-- форма -->
    <form v-if="open" id="memory-form" class="mx-rise rounded-card bg-surface p-5 shadow-soft" @submit.prevent="save">
      <div class="mb-4 flex items-center justify-between">
        <h2 class="text-h3">{{ editing ? t('about.edit_title') : t('about.add_title') }}</h2>
        <button type="button" class="press grid size-10 place-items-center rounded-full bg-surface-2" :aria-label="t('common.cancel')" @click="open = false"><X class="size-5" /></button>
      </div>

      <input ref="fileInput" type="file" accept="image/*" class="sr-only" tabindex="-1" aria-hidden="true" @change="onPhoto" />
      <button type="button" class="press relative flex aspect-[4/3] w-full items-center justify-center overflow-hidden rounded-tile bg-surface-2 text-muted" :disabled="photoBusy" @click="fileInput?.click()">
        <img v-if="form.photo_url" :src="form.photo_url" alt="" class="absolute inset-0 size-full object-cover" />
        <span class="relative flex items-center gap-2 rounded-full px-4 py-2 text-small font-semibold" :class="form.photo_url ? 'bg-ink/60 text-white' : ''">
          <ImagePlus v-if="!form.photo_url" class="size-6" /><Camera v-else class="size-5" />
          {{ photoBusy ? t('circle.uploading') : form.photo_url ? t('about.photo_change') : t('about.photo_add') }}
        </span>
      </button>
      <button v-if="form.photo_url" type="button" class="mt-2 text-small font-semibold text-coral-ink" @click="form.photo_url = null">{{ t('about.photo_delete') }}</button>

      <p class="mt-5 text-small font-semibold">{{ t('about.album') }}</p>
      <div class="mt-2 flex flex-wrap gap-2">
        <Chip v-for="a in albums" :key="a" :active="form.album === a" @click="form.album = a">{{ a }}</Chip>
      </div>
      <input v-model="form.album" maxlength="40" :placeholder="t('about.album_ph')" class="mt-2" :class="inputCls" />

      <div class="mt-5 grid grid-cols-[1fr_7rem] gap-3">
        <div>
          <label for="m-title" class="text-small font-semibold">{{ t('about.title') }}</label>
          <input id="m-title" v-model="form.title" maxlength="80" :placeholder="t('about.title_ph')" class="mt-2" :class="inputCls" />
        </div>
        <div>
          <label for="m-year" class="text-small font-semibold">{{ t('about.year') }}</label>
          <input id="m-year" v-model="form.year" inputmode="numeric" maxlength="4" placeholder="1975" class="mt-2 tabular" :class="inputCls" />
        </div>
      </div>

      <label for="m-text" class="mt-5 block text-small font-semibold">{{ t('about.text') }}</label>
      <textarea id="m-text" v-model="form.text" rows="4" maxlength="1000" :placeholder="t('about.text_ph')"
        class="mt-2 min-h-28 w-full resize-y rounded-tile border-[1.5px] border-transparent bg-surface-2 px-5 py-4 text-ink placeholder:text-muted field-focus focus:outline-none focus-visible:border-indigo" />

      <ErrorText :text="error" />
      <Button class="mt-5" type="submit" block :loading="saving" :disabled="photoBusy">{{ t('common.save') }}</Button>
      <Button v-if="editing" class="mt-3" variant="danger" block @click="remove(editing)"><Trash2 class="size-5" /> {{ t('about.delete') }}</Button>
    </form>

    <div v-if="loadError" class="mt-5 rounded-card bg-surface shadow-soft p-5">
      <ErrorText :text="loadError" />
      <Button class="mt-4" variant="secondary" @click="load">{{ t('common.retry') }}</Button>
    </div>
    <div v-else-if="!items" class="mt-5"><Skeleton :rows="3" h="h-28" /></div>
    <div v-else-if="!items.length && !open" class="mt-5 flex flex-col items-center rounded-card bg-surface shadow-soft px-6 py-10 text-center">
      <img src="/icons/heart.webp" alt="" width="96" height="96" class="sun-float size-24" />
      <p class="mt-4 max-w-sm text-body">{{ t('about.empty') }}</p>
    </div>

    <section v-for="[album, list] in groups" :key="album" class="mt-7">
      <h2 class="mb-3 flex items-baseline justify-between text-h2">{{ album }} <span class="text-small font-medium text-muted">{{ t('about.count', { n: list.length }) }}</span></h2>
      <ul class="stagger grid grid-cols-1 gap-3 md:grid-cols-2">
        <li v-for="x in list" :key="x.id">
          <button type="button" class="press card-link flex w-full gap-3.5 rounded-card bg-surface p-3 text-left shadow-soft" @click="start(x)">
            <img v-if="x.photo_url" :src="x.photo_url" alt="" class="size-20 shrink-0 rounded-tile object-cover" />
            <span v-else class="grid size-20 shrink-0 place-items-center rounded-tile bg-indigo-soft text-[2rem]" aria-hidden="true">📝</span>
            <span class="min-w-0 flex-1 py-0.5">
              <span class="flex items-baseline gap-2">
                <span class="truncate text-h3">{{ x.title || x.text.slice(0, 40) }}</span>
                <span v-if="x.year" class="shrink-0 text-small text-muted tabular">{{ x.year }}</span>
              </span>
              <span v-if="x.text && x.title" class="mt-0.5 line-clamp-2 block text-small text-muted">{{ x.text }}</span>
              <span v-if="x.author" class="mt-1 block text-caption text-muted">{{ t('about.added_by', { name: x.author }) }}</span>
            </span>
            <Pencil class="mt-1 size-4 shrink-0 text-muted" aria-hidden="true" />
          </button>
        </li>
      </ul>
    </section>
  </div>
</template>
