<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { LteDashboardLayout, type MenuNode } from '@adminlte/vue'
import { RouterView, useRoute } from 'vue-router'

import { apiRequest } from './services/api'

interface SessionResponse {
  authenticated: boolean
  username: string | null
}

const route = useRoute()
const menu: MenuNode[] = [
  { type: 'header', text: 'Rozmowy' },
  { type: 'item', text: 'Zarząd', href: '/', icon: 'bi-people' },
  { type: 'header', text: 'Konfiguracja' },
  { type: 'item', text: 'Agenci AI', href: '/agents', icon: 'bi-robot' },
  { type: 'item', text: 'Wspólne informacje', href: '/shared-info', icon: 'bi-journal-text' },
]

const username = ref<string | null>(null)
const password = ref('')
const isLoadingSession = ref(true)
const isSubmitting = ref(false)
const authError = ref('')
const pageTitle = computed(() => {
  if (route.path === '/agents') return 'Agenci AI'
  if (route.path === '/shared-info') return 'Wspólne informacje'
  return 'Zarząd'
})

async function loadSession() {
  try {
    const session = await apiRequest<SessionResponse>('auth/session/')
    username.value = session.authenticated ? session.username : null
  } catch (error) {
    authError.value =
      error instanceof Error ? error.message : 'Nie udało się sprawdzić sesji logowania.'
  } finally {
    isLoadingSession.value = false
  }
}

async function signIn() {
  isSubmitting.value = true
  authError.value = ''

  try {
    const session = await apiRequest<SessionResponse>('auth/login/', {
      method: 'POST',
      body: { username: loginName.value, password: password.value },
    })
    username.value = session.username
    password.value = ''
  } catch (error) {
    authError.value = error instanceof Error ? error.message : 'Nie udało się zalogować.'
  } finally {
    isSubmitting.value = false
  }
}

const loginName = ref('')

async function signOut() {
  authError.value = ''
  try {
    await apiRequest<SessionResponse>('auth/logout/', { method: 'POST' })
    username.value = null
  } catch (error) {
    authError.value = error instanceof Error ? error.message : 'Nie udało się wylogować.'
  }
}

onMounted(loadSession)
</script>

<template>
  <div v-if="isLoadingSession" class="d-flex min-vh-100 align-items-center justify-content-center">
    <div class="spinner-border text-primary" role="status">
      <span class="visually-hidden">Sprawdzam sesję...</span>
    </div>
  </div>

  <main
    v-else-if="!username"
    class="login-page d-flex min-vh-100 align-items-center justify-content-center bg-body-tertiary p-3"
  >
    <section class="card shadow-sm login-card">
      <div class="card-body p-4 p-md-5">
        <div class="mb-4 text-center">
          <div class="login-mark mb-3"><i class="bi bi-buildings" aria-hidden="true"></i></div>
          <h1 class="h3 mb-1">AICompany</h1>
          <p class="text-body-secondary mb-0">Zaloguj się do swojego workspace'u</p>
        </div>

        <div v-if="authError" class="alert alert-danger" role="alert">{{ authError }}</div>

        <form @submit.prevent="signIn">
          <div class="mb-3">
            <label class="form-label" for="login-name">Nazwa użytkownika</label>
            <input
              id="login-name"
              v-model="loginName"
              class="form-control"
              type="text"
              autocomplete="username"
              required
            />
          </div>
          <div class="mb-4">
            <label class="form-label" for="login-password">Hasło</label>
            <input
              id="login-password"
              v-model="password"
              class="form-control"
              type="password"
              autocomplete="current-password"
              required
            />
          </div>
          <button class="btn btn-primary w-100" type="submit" :disabled="isSubmitting">
            {{ isSubmitting ? 'Logowanie...' : 'Zaloguj się' }}
          </button>
        </form>

        <p class="small text-body-secondary text-center mt-3 mb-0">
          Konto musi zostać utworzone wcześniej przez administratora.
        </p>
      </div>
    </section>
  </main>

  <LteDashboardLayout v-else :menu-items="menu" brand-text="AICompany" :current-path="route.path">
    <LteAppContent :title="pageTitle">
      <div class="d-flex align-items-center justify-content-end gap-3 mb-3">
        <span class="text-body-secondary">{{ username }}</span>
        <button class="btn btn-outline-secondary btn-sm" type="button" @click="signOut">
          Wyloguj
        </button>
      </div>
      <RouterView />
    </LteAppContent>
  </LteDashboardLayout>
</template>

<style scoped>
.login-card {
  width: min(100%, 28rem);
}

.login-mark {
  display: inline-grid;
  width: 3rem;
  height: 3rem;
  place-items: center;
  border-radius: 0.75rem;
  background: var(--bs-primary);
  color: #fff;
  font-size: 1.35rem;
}
</style>
