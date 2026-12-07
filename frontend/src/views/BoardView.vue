<script setup lang="ts">
import { computed, nextTick, onMounted, ref } from 'vue'
import type { DirectChatContact, DirectChatMessage } from '@adminlte/vue'

import { apiRequest } from '../services/api'

interface ChatAgent {
  id: number
  name: string
  role: string
}

interface Conversation {
  id: number
  agent_id: number
  agent_name: string
  title: string
  created_at: string
  last_activity: string
  last_message_preview: string
}

interface StoredMessage {
  id: number
  role: 'user' | 'assistant'
  content: string
  created_at: string
}

interface ConversationDetails {
  conversation: Conversation
  messages: StoredMessage[]
}

interface SendMessageResponse {
  conversation: Conversation
  assistant_message: StoredMessage
  proposals: Array<{ id: number; key: string }>
}

const agents = ref<ChatAgent[]>([])
const conversations = ref<Conversation[]>([])
const activeConversation = ref<Conversation | null>(null)
const messages = ref<DirectChatMessage[]>([])
const messageDraft = ref('')
const newAgentId = ref<number | null>(null)
const messagesContainer = ref<HTMLElement | null>(null)
const isLoadingWorkspace = ref(true)
const isLoadingConversation = ref(false)
const isCreatingConversation = ref(false)
const isSending = ref(false)
const loadError = ref('')
const chatError = ref('')
const pendingProposalCount = ref(0)
const userImage =
  'data:image/svg+xml,%3Csvg xmlns=%22http://www.w3.org/2000/svg%22 viewBox=%220 0 40 40%22%3E%3Crect width=%2240%22 height=%2240%22 rx=%2220%22 fill=%22%23e9ecef%22/%3E%3Ccircle cx=%2220%22 cy=%2215%22 r=%227%22 fill=%22%236c757d%22/%3E%3Cpath d=%22M7 37c1-8 6-12 13-12s12 4 13 12%22 fill=%22%236c757d%22/%3E%3C/svg%3E'
const agentImage =
  'data:image/svg+xml,%3Csvg xmlns=%22http://www.w3.org/2000/svg%22 viewBox=%220 0 40 40%22%3E%3Crect width=%2240%22 height=%2240%22 rx=%2220%22 fill=%22%23cfe2ff%22/%3E%3Ccircle cx=%2220%22 cy=%2215%22 r=%227%22 fill=%22%230d6efd%22/%3E%3Cpath d=%22M7 37c1-8 6-12 13-12s12 4 13 12%22 fill=%22%230d6efd%22/%3E%3C/svg%3E'

const activeAgentName = computed(() => activeConversation.value?.agent_name ?? '')
const contacts = computed<DirectChatContact[]>(() =>
  agents.value.map((agent) => ({
    name: agent.name,
    image: agentImage,
    date: '',
    preview: agent.role,
  })),
)

function timestamp(date: string | Date = new Date()): string {
  return new Intl.DateTimeFormat('pl-PL', {
    hour: '2-digit',
    minute: '2-digit',
  }).format(date instanceof Date ? date : new Date(date))
}

function proposalNoun(count: number): string {
  if (count === 1) return 'propozycję'
  if (count % 10 >= 2 && count % 10 <= 4 && (count % 100 < 12 || count % 100 > 14)) {
    return 'propozycje'
  }
  return 'propozycji'
}

function displayMessage(message: StoredMessage, agentName: string): DirectChatMessage {
  const isOwn = message.role === 'user'
  return {
    from: isOwn ? 'Ty' : agentName,
    image: isOwn ? userImage : agentImage,
    timestamp: timestamp(message.created_at),
    text: message.content,
    isOwn,
  }
}

async function scrollToLatestMessage() {
  await nextTick()
  if (messagesContainer.value) {
    messagesContainer.value.scrollTop = messagesContainer.value.scrollHeight
  }
}

async function loadWorkspace() {
  isLoadingWorkspace.value = true
  loadError.value = ''

  try {
    const [agentResponse, conversationResponse] = await Promise.all([
      apiRequest<{ agents: ChatAgent[] }>('agents/'),
      apiRequest<{ conversations: Conversation[] }>('conversations/'),
    ])
    agents.value = agentResponse.agents
    conversations.value = conversationResponse.conversations
    newAgentId.value = agentResponse.agents[0]?.id ?? null
    const firstConversation = conversationResponse.conversations[0]
    if (firstConversation) {
      await openConversation(firstConversation)
    }
  } catch (error) {
    loadError.value = error instanceof Error ? error.message : 'Nie udało się pobrać konwersacji.'
  } finally {
    isLoadingWorkspace.value = false
  }
}

function updateConversationList(conversation: Conversation) {
  conversations.value = [
    conversation,
    ...conversations.value.filter((item) => item.id !== conversation.id),
  ].sort((first, second) => second.last_activity.localeCompare(first.last_activity))
}

async function openConversation(conversation: Conversation) {
  if (isSending.value) return
  isLoadingConversation.value = true
  chatError.value = ''
  pendingProposalCount.value = 0
  activeConversation.value = conversation
  messages.value = []

  try {
    const details = await apiRequest<ConversationDetails>(`conversations/${conversation.id}/`)
    activeConversation.value = details.conversation
    updateConversationList(details.conversation)
    messages.value = details.messages.map((message) =>
      displayMessage(message, details.conversation.agent_name),
    )
    await scrollToLatestMessage()
  } catch (error) {
    chatError.value = error instanceof Error ? error.message : 'Nie udało się wczytać konwersacji.'
  } finally {
    isLoadingConversation.value = false
  }
}

async function createConversation(agentId = newAgentId.value) {
  if (agentId === null || isCreatingConversation.value || isSending.value) return
  isCreatingConversation.value = true
  chatError.value = ''

  try {
    const result = await apiRequest<{ conversation: Conversation }>('conversations/', {
      method: 'POST',
      body: { agent_id: agentId },
    })
    activeConversation.value = result.conversation
    messages.value = []
    pendingProposalCount.value = 0
    updateConversationList(result.conversation)
    await scrollToLatestMessage()
  } catch (error) {
    chatError.value = error instanceof Error ? error.message : 'Nie udało się utworzyć konwersacji.'
  } finally {
    isCreatingConversation.value = false
  }
}

async function sendMessage() {
  const text = messageDraft.value.trim()
  const conversation = activeConversation.value
  if (!text || !conversation || isSending.value) return

  isSending.value = true
  chatError.value = ''
  messages.value.push({
    from: 'Ty',
    image: userImage,
    timestamp: timestamp(),
    text,
    isOwn: true,
  })
  messageDraft.value = ''
  await scrollToLatestMessage()

  try {
    const result = await apiRequest<SendMessageResponse>(
      `conversations/${conversation.id}/messages/`,
      {
        method: 'POST',
        body: { message: text },
      },
    )
    activeConversation.value = result.conversation
    updateConversationList(result.conversation)
    messages.value.push(displayMessage(result.assistant_message, conversation.agent_name))
    pendingProposalCount.value += result.proposals.length
  } catch (error) {
    chatError.value = error instanceof Error ? error.message : 'Nie udało się wysłać wiadomości.'
    try {
      const response = await apiRequest<{ conversations: Conversation[] }>('conversations/')
      conversations.value = response.conversations
    } catch (refreshError) {
      loadError.value =
        refreshError instanceof Error
          ? refreshError.message
          : 'Nie udało się odświeżyć listy konwersacji.'
    }
  } finally {
    isSending.value = false
    await scrollToLatestMessage()
  }
}

onMounted(loadWorkspace)
</script>

<template>
  <div class="mb-3">
    <h1 class="h3 mb-1">Wirtualny zarząd</h1>
    <p class="text-body-secondary mb-0">
      Wspólne informacje możesz wstawiać do promptów przez shortcode
      <code v-pre>{{shared:key}}</code
      >.
    </p>
  </div>

  <div v-if="loadError" class="alert alert-danger" role="alert">{{ loadError }}</div>
  <div v-if="agents.length === 0 && !isLoadingWorkspace" class="alert alert-info">
    Dodaj najpierw agenta na karcie <RouterLink to="/agents">Agenci AI</RouterLink>.
  </div>

  <div class="row g-3">
    <aside class="col-12 col-xl-3">
      <section class="card conversation-sidebar">
        <div class="card-header">
          <h2 class="card-title">Konwersacje</h2>
        </div>
        <div class="card-body">
          <label class="form-label" for="new-conversation-agent">Nowa rozmowa z</label>
          <div class="d-flex gap-2 mb-3">
            <select
              id="new-conversation-agent"
              v-model.number="newAgentId"
              class="form-select form-select-sm"
              :disabled="agents.length === 0 || isCreatingConversation"
            >
              <option v-for="agent in agents" :key="agent.id" :value="agent.id">
                {{ agent.name }}
              </option>
            </select>
            <button
              class="btn btn-primary btn-sm flex-shrink-0"
              type="button"
              :disabled="newAgentId === null || isCreatingConversation || isSending"
              aria-label="Utwórz nową konwersację"
              @click="createConversation()"
            >
              <i class="bi bi-plus-lg" aria-hidden="true"></i>
            </button>
          </div>

          <div v-if="isLoadingWorkspace" class="text-center py-3">
            <span class="spinner-border spinner-border-sm text-primary" role="status"></span>
            <span class="visually-hidden">Pobieranie konwersacji...</span>
          </div>
          <div v-else-if="conversations.length === 0" class="small text-body-secondary py-2">
            Nie masz jeszcze zapisanych rozmów.
          </div>
          <ul v-else class="conversation-list">
            <li v-for="conversation in conversations" :key="conversation.id">
              <button
                type="button"
                class="conversation-link"
                :class="{ active: activeConversation?.id === conversation.id }"
                :disabled="isSending || isLoadingConversation"
                @click="openConversation(conversation)"
              >
                <strong>{{ conversation.title || `Rozmowa z ${conversation.agent_name}` }}</strong>
                <small class="conversation-agent">{{ conversation.agent_name }}</small>
                <small class="conversation-preview">
                  {{ conversation.last_message_preview || 'Brak wiadomości' }}
                </small>
                <small class="conversation-date">{{ timestamp(conversation.last_activity) }}</small>
              </button>
            </li>
          </ul>
        </div>
      </section>
    </aside>

    <main class="col-12 col-xl-9">
      <div v-if="chatError" class="alert alert-danger" role="alert">{{ chatError }}</div>

      <LteDirectChat
        :title="
          activeConversation
            ? activeConversation.title || `Rozmowa z ${activeConversation.agent_name}`
            : 'Rozmowa z zarządem'
        "
        :messages="messages"
        :contacts="contacts"
        class="board-chat"
      >
        <template #messages>
          <div ref="messagesContainer" role="log" aria-live="polite">
            <div v-if="isLoadingConversation" class="chat-empty-state">
              <span class="spinner-border text-primary" role="status"></span>
              <span>Wczytywanie rozmowy...</span>
            </div>
            <div v-else-if="!activeConversation" class="chat-empty-state">
              <i class="bi bi-chat-dots" aria-hidden="true"></i>
              <p class="mb-1">Wybierz lub utwórz konwersację</p>
              <span>Historia rozmów zapisuje się na Twoim koncie.</span>
            </div>
            <div v-else>
              <div
                v-for="(message, index) in messages"
                :key="index"
                class="direct-chat-msg"
                :class="{ end: message.isOwn }"
              >
                <div class="direct-chat-infos clearfix">
                  <span
                    class="direct-chat-name"
                    :class="message.isOwn ? 'float-end' : 'float-start'"
                    >{{ message.from }}</span
                  >
                  <span
                    class="direct-chat-timestamp"
                    :class="message.isOwn ? 'float-start' : 'float-end'"
                    >{{ message.timestamp }}</span
                  >
                </div>
                <img class="direct-chat-img" :src="message.image" :alt="message.from" />
                <div class="direct-chat-text">{{ message.text }}</div>
              </div>
              <div v-if="isSending" class="direct-chat-msg">
                <div class="direct-chat-infos clearfix">
                  <span class="direct-chat-name float-start">{{ activeAgentName }} pisze...</span>
                </div>
                <img class="direct-chat-img" :src="agentImage" :alt="activeAgentName" />
                <div class="direct-chat-text d-flex align-items-center gap-2">
                  <span class="spinner-border spinner-border-sm" role="status"></span>
                  <span>{{ activeAgentName }} pisze...</span>
                </div>
              </div>
            </div>
          </div>
        </template>

        <template #contacts>
          <ul class="agent-contacts">
            <li v-for="agent in agents" :key="agent.id">
              <button
                type="button"
                class="agent-contact"
                :disabled="isCreatingConversation || isSending"
                @click="createConversation(agent.id)"
              >
                <img :src="agentImage" :alt="agent.name" />
                <span>
                  <strong>Nowa rozmowa</strong>
                  <small>{{ agent.name }} · {{ agent.role }}</small>
                </span>
              </button>
            </li>
          </ul>
        </template>

        <template #footer>
          <div v-if="pendingProposalCount" class="alert alert-warning mb-2" role="status">
            Agent przygotował {{ pendingProposalCount }} {{ proposalNoun(pendingProposalCount) }}.
            <RouterLink to="/shared-info">Przejdź do zatwierdzenia</RouterLink>.
          </div>
          <form class="chat-compose d-flex align-items-end gap-2" @submit.prevent="sendMessage">
            <label class="visually-hidden" for="chat-message">Twoja wiadomość</label>
            <textarea
              id="chat-message"
              v-model="messageDraft"
              class="form-control"
              rows="2"
              placeholder="Napisz wiadomość..."
              aria-label="Twoja wiadomość"
              :disabled="!activeConversation || isSending || isLoadingConversation"
              @keydown.enter.exact.prevent="sendMessage"
            ></textarea>
            <button
              class="btn btn-primary"
              type="submit"
              :disabled="
                !activeConversation || isSending || isLoadingConversation || !messageDraft.trim()
              "
              aria-label="Wyślij wiadomość"
            >
              <span
                v-if="isSending"
                class="spinner-border spinner-border-sm"
                aria-hidden="true"
              ></span>
              <i v-else class="bi bi-send" aria-hidden="true"></i>
              <span class="d-none d-sm-inline ms-1">
                {{ isSending ? 'Odpowiadanie...' : 'Wyślij' }}
              </span>
            </button>
          </form>
        </template>
      </LteDirectChat>
    </main>
  </div>
</template>

<style scoped>
.conversation-sidebar {
  max-height: 72vh;
}

.conversation-sidebar :deep(.card-body) {
  overflow-y: auto;
}

.conversation-list {
  display: grid;
  gap: 0.25rem;
  margin: 0;
  padding: 0;
  list-style: none;
}

.conversation-link {
  display: grid;
  width: 100%;
  gap: 0.2rem;
  padding: 0.65rem;
  border: 0;
  border-radius: var(--bs-border-radius);
  background: transparent;
  color: var(--bs-body-color);
  text-align: left;
}

.conversation-link:hover,
.conversation-link.active {
  background: var(--bs-secondary-bg);
}

.conversation-link small {
  color: var(--bs-secondary-color);
}

.conversation-link .conversation-preview {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.conversation-date {
  font-size: 0.75rem;
}

.board-chat {
  min-height: 34rem;
}

.board-chat :deep(.card-body) {
  min-height: 31rem;
}

.board-chat :deep(.direct-chat-messages) {
  height: calc(100vh - 24rem);
  min-height: 28rem;
  max-height: 56rem;
}

.chat-empty-state {
  display: grid;
  min-height: 27rem;
  place-content: center;
  gap: 0.75rem;
  padding: 1.5rem;
  color: var(--bs-secondary-color);
  text-align: center;
}

.chat-empty-state i {
  font-size: 2rem;
}

.chat-empty-state p {
  color: var(--bs-body-color);
  font-weight: 600;
}

.chat-compose textarea {
  resize: vertical;
}

.agent-contacts {
  margin: 0;
  padding: 0;
  list-style: none;
}

.agent-contact {
  display: flex;
  width: 100%;
  align-items: center;
  gap: 0.75rem;
  padding: 0.75rem;
  border: 0;
  background: transparent;
  color: var(--bs-body-color);
  text-align: left;
}

.agent-contact:hover {
  background: var(--bs-secondary-bg);
}

.agent-contact img {
  width: 2.5rem;
  height: 2.5rem;
  border-radius: 50%;
}

.agent-contact span {
  display: grid;
}

.agent-contact small {
  color: var(--bs-secondary-color);
}

@media (max-width: 1199.98px) {
  .conversation-sidebar {
    max-height: 28rem;
  }

  .board-chat :deep(.direct-chat-messages) {
    height: calc(100vh - 26rem);
  }
}
</style>
