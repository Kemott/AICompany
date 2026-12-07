<script setup lang="ts">
import { onMounted, ref } from 'vue'

import { apiRequest } from '../services/api'

interface AIAgent {
  id: number
  name: string
  role: string
  description: string
  instructions: string
  model_path: string
  gpu: 'auto' | 'true' | 'false'
  context_size: number
  is_active: boolean
  created_at: string
}

interface AgentForm {
  name: string
  role: string
  description: string
  instructions: string
  model_path: string
  gpu: AIAgent['gpu']
  context_size: number
}

interface SharedInformationShortcut {
  key: string
  shortcode: string
}

function emptyForm(): AgentForm {
  return {
    name: '',
    role: '',
    description: '',
    instructions: '',
    model_path: '',
    gpu: 'auto',
    context_size: 8192,
  }
}

const agents = ref<AIAgent[]>([])
const sharedInformationShortcuts = ref<SharedInformationShortcut[]>([])
const form = ref<AgentForm>(emptyForm())
const isLoading = ref(true)
const isSaving = ref(false)
const loadError = ref('')
const saveError = ref('')
const successMessage = ref('')

async function loadAgents() {
  isLoading.value = true
  loadError.value = ''

  try {
    const [agentResponse, sharedInfoResponse] = await Promise.all([
      apiRequest<{ agents: AIAgent[] }>('agents/'),
      apiRequest<{ items: SharedInformationShortcut[] }>('shared-info/'),
    ])
    agents.value = agentResponse.agents
    sharedInformationShortcuts.value = sharedInfoResponse.items
  } catch (error) {
    loadError.value = error instanceof Error ? error.message : 'Nie udało się pobrać agentów.'
  } finally {
    isLoading.value = false
  }
}

async function createAgent() {
  isSaving.value = true
  saveError.value = ''
  successMessage.value = ''

  try {
    const agent = await apiRequest<AIAgent>('agents/', {
      method: 'POST',
      body: form.value,
    })
    agents.value = [agent, ...agents.value]
    form.value = emptyForm()
    successMessage.value = 'Agent został zapisany. Model nie został jeszcze uruchomiony.'
  } catch (error) {
    saveError.value = error instanceof Error ? error.message : 'Nie udało się zapisać agenta.'
  } finally {
    isSaving.value = false
  }
}

onMounted(loadAgents)
</script>

<template>
  <div class="row g-4">
    <div class="col-12 col-xl-5">
      <section class="card h-100">
        <div class="card-header">
          <h2 class="card-title">Utwórz agenta AI</h2>
        </div>
        <form class="card-body" @submit.prevent="createAgent">
          <div class="mb-3">
            <label class="form-label" for="agent-name">Imię i nazwisko / nazwa</label>
            <input
              id="agent-name"
              v-model="form.name"
              class="form-control"
              maxlength="100"
              required
            />
          </div>

          <div class="mb-3">
            <label class="form-label" for="agent-role">Rola w zarządzie</label>
            <input
              id="agent-role"
              v-model="form.role"
              class="form-control"
              maxlength="120"
              placeholder="np. Dyrektor finansowy"
              required
            />
          </div>

          <div class="mb-3">
            <label class="form-label" for="agent-description">Krótki opis</label>
            <textarea
              id="agent-description"
              v-model="form.description"
              class="form-control"
              rows="2"
              maxlength="2000"
            ></textarea>
          </div>

          <div class="mb-4">
            <label class="form-label" for="agent-instructions">Instrukcje systemowe</label>
            <textarea
              id="agent-instructions"
              v-model="form.instructions"
              class="form-control"
              rows="5"
              maxlength="20000"
              placeholder="Opisz rolę agenta, zakres wiedzy i sposób odpowiadania."
              required
            ></textarea>
            <div class="form-text">
              Instrukcje zostaną przekazane do bielik.Agent jako system prompt. Wstaw shortcode, aby
              dodać do niego wspólną informację:
              <span v-for="shortcut in sharedInformationShortcuts" :key="shortcut.key">
                <code class="ms-1">{{ shortcut.shortcode }}</code>
              </span>
              <span v-if="sharedInformationShortcuts.length === 0">
                Utwórz je w zakładce Wspólne informacje.
              </span>
            </div>
          </div>

          <h3 class="h6 border-top pt-3 mb-3">Ustawienia biblioteki Bielik</h3>
          <div class="mb-3">
            <label class="form-label" for="agent-model-path">Ścieżka do modelu</label>
            <input
              id="agent-model-path"
              v-model="form.model_path"
              class="form-control"
              maxlength="1024"
              placeholder="Pozostaw puste, aby użyć modelu domyślnego"
            />
            <div class="form-text">Ścieżka lokalna na serwerze aplikacji.</div>
          </div>

          <div class="row g-3 mb-4">
            <div class="col-sm-6">
              <label class="form-label" for="agent-gpu">GPU</label>
              <select id="agent-gpu" v-model="form.gpu" class="form-select">
                <option value="auto">Automatycznie</option>
                <option value="true">Włączone</option>
                <option value="false">Wyłączone</option>
              </select>
            </div>
            <div class="col-sm-6">
              <label class="form-label" for="agent-context">Rozmiar kontekstu</label>
              <input
                id="agent-context"
                v-model.number="form.context_size"
                class="form-control"
                type="number"
                min="512"
                max="131072"
                step="512"
                required
              />
            </div>
          </div>

          <div v-if="saveError" class="alert alert-danger" role="alert">{{ saveError }}</div>
          <div v-if="successMessage" class="alert alert-success" role="status">
            {{ successMessage }}
          </div>
          <button
            class="btn btn-primary"
            type="submit"
            :disabled="
              isSaving || !form.name.trim() || !form.role.trim() || !form.instructions.trim()
            "
          >
            <i class="bi bi-person-plus me-1" aria-hidden="true"></i>
            {{ isSaving ? 'Zapisywanie...' : 'Dodaj agenta' }}
          </button>
        </form>
      </section>
    </div>

    <div class="col-12 col-xl-7">
      <section class="card">
        <div class="card-header d-flex align-items-center justify-content-between">
          <h2 class="card-title">Twój zarząd</h2>
          <span class="badge text-bg-secondary">{{ agents.length }}</span>
        </div>

        <div v-if="isLoading" class="card-body text-center py-5">
          <span class="spinner-border spinner-border-sm text-primary" role="status"></span>
          <span class="visually-hidden">Pobieranie agentów...</span>
        </div>
        <div v-else-if="loadError" class="card-body">
          <div class="alert alert-danger mb-3" role="alert">{{ loadError }}</div>
          <button class="btn btn-outline-primary btn-sm" type="button" @click="loadAgents">
            Spróbuj ponownie
          </button>
        </div>
        <div v-else-if="agents.length === 0" class="card-body text-center py-5">
          <i class="bi bi-people display-6 text-body-secondary" aria-hidden="true"></i>
          <p class="mb-0 mt-2 text-body-secondary">Nie masz jeszcze żadnych agentów.</p>
        </div>
        <ul v-else class="list-group list-group-flush">
          <li v-for="agent in agents" :key="agent.id" class="list-group-item p-3">
            <div class="d-flex align-items-start gap-3">
              <div class="agent-avatar">
                {{ agent.name.slice(0, 1).toLocaleUpperCase('pl-PL') }}
              </div>
              <div class="min-w-0 flex-grow-1">
                <div class="d-flex flex-wrap align-items-baseline gap-2">
                  <h3 class="h6 mb-0">{{ agent.name }}</h3>
                  <span class="badge text-bg-light">{{ agent.role }}</span>
                </div>
                <p v-if="agent.description" class="small text-body-secondary mt-2 mb-0">
                  {{ agent.description }}
                </p>
                <div class="small text-body-secondary mt-2">
                  GPU: {{ agent.gpu }} · kontekst: {{ agent.context_size }}
                  <span v-if="agent.model_path"> · model: {{ agent.model_path }}</span>
                  <span v-else> · model domyślny</span>
                </div>
              </div>
              <span class="badge text-bg-success">Aktywny</span>
            </div>
          </li>
        </ul>
      </section>
    </div>
  </div>
</template>

<style scoped>
.agent-avatar {
  display: grid;
  width: 2.75rem;
  height: 2.75rem;
  flex: 0 0 2.75rem;
  place-items: center;
  border-radius: 50%;
  background: var(--bs-primary-bg-subtle);
  color: var(--bs-primary-text-emphasis);
  font-weight: 700;
}
</style>
