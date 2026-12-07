<script setup lang="ts">
import { onMounted, ref } from 'vue'

import { apiRequest } from '../services/api'

interface SharedInformation {
  id: number
  key: string
  shortcode: string
  content: string
  created_at: string
  updated_at: string
}

interface SharedInfoChange {
  id: number
  key: string
  agent_id: number
  agent_name: string
  proposed_content: string
  base_exists: boolean
  base_content: string
  status: 'pending' | 'approved' | 'rejected' | 'conflict'
  created_at: string
}

interface SharedInfoResponse {
  items: SharedInformation[]
  proposals: SharedInfoChange[]
}

const items = ref<SharedInformation[]>([])
const proposals = ref<SharedInfoChange[]>([])
const keyDraft = ref('')
const contentDraft = ref('')
const isLoading = ref(true)
const isCreating = ref(false)
const savingId = ref<number | null>(null)
const reviewingId = ref<number | null>(null)
const loadError = ref('')
const actionError = ref('')
const successMessage = ref('')

async function loadSharedInformation() {
  isLoading.value = true
  loadError.value = ''

  try {
    const response = await apiRequest<SharedInfoResponse>('shared-info/')
    items.value = response.items
    proposals.value = response.proposals
  } catch (error) {
    loadError.value =
      error instanceof Error ? error.message : 'Nie udało się pobrać wspólnych informacji.'
  } finally {
    isLoading.value = false
  }
}

async function createInformation() {
  isCreating.value = true
  actionError.value = ''
  successMessage.value = ''

  try {
    const item = await apiRequest<SharedInformation>('shared-info/', {
      method: 'POST',
      body: { key: keyDraft.value, content: contentDraft.value },
    })
    items.value = [...items.value, item].sort((first, second) =>
      first.key.localeCompare(second.key),
    )
    keyDraft.value = ''
    contentDraft.value = ''
    successMessage.value = 'Wspólna informacja została dodana.'
  } catch (error) {
    actionError.value =
      error instanceof Error ? error.message : 'Nie udało się dodać wspólnej informacji.'
  } finally {
    isCreating.value = false
  }
}

async function saveInformation(item: SharedInformation, content: string) {
  savingId.value = item.id
  actionError.value = ''
  successMessage.value = ''

  try {
    const updated = await apiRequest<SharedInformation>(`shared-info/${item.id}/`, {
      method: 'PATCH',
      body: { content },
    })
    items.value = items.value.map((current) => (current.id === updated.id ? updated : current))
    successMessage.value = `Zapisano {{shared:${item.key}}}.`
  } catch (error) {
    actionError.value =
      error instanceof Error ? error.message : 'Nie udało się zapisać wspólnej informacji.'
  } finally {
    savingId.value = null
  }
}

async function reviewProposal(change: SharedInfoChange, action: 'approve' | 'reject') {
  reviewingId.value = change.id
  actionError.value = ''
  successMessage.value = ''

  try {
    await apiRequest<SharedInfoChange>(`shared-info/changes/${change.id}/`, {
      method: 'POST',
      body: { action },
    })
    successMessage.value =
      action === 'approve'
        ? 'Propozycja agenta została zatwierdzona.'
        : 'Propozycja została odrzucona.'
    await loadSharedInformation()
  } catch (error) {
    actionError.value =
      error instanceof Error ? error.message : 'Nie udało się rozpatrzyć propozycji.'
    await loadSharedInformation()
  } finally {
    reviewingId.value = null
  }
}

function currentValue(key: string): string {
  return items.value.find((item) => item.key === key)?.content ?? 'Informacja nie istnieje.'
}

onMounted(loadSharedInformation)
</script>

<template>
  <div class="row g-4">
    <div class="col-12 col-xl-7">
      <section class="card">
        <div class="card-header">
          <h2 class="card-title">Wspólna baza wiedzy</h2>
        </div>
        <div class="card-body">
          <p class="text-body-secondary">
            Właściciel może edytować te informacje bezpośrednio. Agenci odwołują się do nich w
            instrukcjach przez shortcode <code v-pre>{{shared:key}}</code
            >. Propozycje zmian od agentów wymagają zatwierdzenia.
          </p>

          <div v-if="loadError" class="alert alert-danger" role="alert">{{ loadError }}</div>
          <div v-if="actionError" class="alert alert-danger" role="alert">{{ actionError }}</div>
          <div v-if="successMessage" class="alert alert-success" role="status">
            {{ successMessage }}
          </div>

          <div v-if="isLoading" class="py-4 text-center">
            <span class="spinner-border spinner-border-sm text-primary" role="status"></span>
            <span class="visually-hidden">Pobieranie wspólnych informacji...</span>
          </div>
          <div v-else-if="!loadError && items.length === 0" class="text-center py-4">
            <i class="bi bi-journal-text display-6 text-body-secondary" aria-hidden="true"></i>
            <p class="text-body-secondary mb-0 mt-2">Baza wiedzy jest jeszcze pusta.</p>
          </div>

          <div v-for="item in items" :key="item.id" class="shared-item border-top py-3">
            <div class="d-flex align-items-center justify-content-between gap-2 mb-2">
              <div>
                <h3 class="h6 mb-1">{{ item.key }}</h3>
                <code>{{ item.shortcode }}</code>
              </div>
              <button
                class="btn btn-outline-primary btn-sm"
                type="button"
                :disabled="savingId === item.id"
                @click="saveInformation(item, item.content)"
              >
                {{ savingId === item.id ? 'Zapisywanie...' : 'Zapisz' }}
              </button>
            </div>
            <textarea
              v-model="item.content"
              class="form-control"
              rows="3"
              maxlength="20000"
              :aria-label="`Treść ${item.key}`"
            ></textarea>
          </div>
        </div>
      </section>

      <section class="card mt-4">
        <div class="card-header">
          <h2 class="card-title">Dodaj informację</h2>
        </div>
        <form class="card-body" @submit.prevent="createInformation">
          <div class="mb-3">
            <label class="form-label" for="shared-key">Klucz shortcode’u</label>
            <input
              id="shared-key"
              v-model="keyDraft"
              class="form-control"
              maxlength="80"
              pattern="[a-z0-9][a-z0-9_-]{0,79}"
              placeholder="np. company_profile"
              required
            />
            <div class="form-text">Używaj małych liter, cyfr, myślników i podkreśleń.</div>
          </div>
          <div class="mb-3">
            <label class="form-label" for="shared-content">Treść</label>
            <textarea
              id="shared-content"
              v-model="contentDraft"
              class="form-control"
              rows="4"
              maxlength="20000"
              required
            ></textarea>
          </div>
          <button
            class="btn btn-primary"
            type="submit"
            :disabled="isCreating || !keyDraft.trim() || !contentDraft.trim()"
          >
            {{ isCreating ? 'Dodawanie...' : 'Dodaj do bazy wiedzy' }}
          </button>
        </form>
      </section>
    </div>

    <div class="col-12 col-xl-5">
      <section class="card">
        <div class="card-header d-flex align-items-center justify-content-between">
          <h2 class="card-title">Propozycje agentów</h2>
          <span class="badge text-bg-secondary">
            {{ proposals.filter((proposal) => proposal.status === 'pending').length }}
          </span>
        </div>
        <div v-if="isLoading" class="card-body text-center py-4">
          <span class="spinner-border spinner-border-sm text-primary" role="status"></span>
          <span class="visually-hidden">Pobieranie propozycji...</span>
        </div>
        <div
          v-else-if="!loadError && proposals.length === 0"
          class="card-body text-center text-body-secondary py-4"
        >
          Brak propozycji do rozpatrzenia.
        </div>
        <ul v-else class="list-group list-group-flush">
          <li v-for="proposal in proposals" :key="proposal.id" class="list-group-item p-3">
            <div class="d-flex align-items-start justify-content-between gap-2">
              <div>
                <h3 class="h6 mb-1">{{ proposal.agent_name }} · {{ proposal.key }}</h3>
                <span
                  class="badge"
                  :class="proposal.status === 'pending' ? 'text-bg-warning' : 'text-bg-danger'"
                >
                  {{ proposal.status === 'pending' ? 'Do zatwierdzenia' : 'Konflikt wersji' }}
                </span>
              </div>
            </div>
            <div v-if="proposal.status === 'conflict'" class="small text-body-secondary mt-2">
              Informacja została zmieniona po utworzeniu propozycji. Aktualna treść:
              <blockquote class="border-start ps-2 mt-1 mb-0">
                {{ currentValue(proposal.key) }}
              </blockquote>
            </div>
            <div class="small mt-2">
              <span class="text-body-secondary">Proponowana treść:</span>
              <blockquote class="border-start ps-2 mt-1 mb-0">
                {{ proposal.proposed_content }}
              </blockquote>
            </div>
            <div v-if="proposal.status === 'pending'" class="d-flex gap-2 mt-3">
              <button
                class="btn btn-primary btn-sm"
                type="button"
                :disabled="reviewingId === proposal.id"
                @click="reviewProposal(proposal, 'approve')"
              >
                Zatwierdź
              </button>
              <button
                class="btn btn-outline-secondary btn-sm"
                type="button"
                :disabled="reviewingId === proposal.id"
                @click="reviewProposal(proposal, 'reject')"
              >
                Odrzuć
              </button>
            </div>
            <div v-else class="mt-3">
              <button
                class="btn btn-outline-secondary btn-sm"
                type="button"
                :disabled="reviewingId === proposal.id"
                @click="reviewProposal(proposal, 'reject')"
              >
                Usuń nieaktualną propozycję
              </button>
            </div>
          </li>
        </ul>
      </section>
    </div>
  </div>
</template>
