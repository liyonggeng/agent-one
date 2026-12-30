<script setup>
import { ref } from 'vue'

const API_BASE = import.meta.env.VITE_API_BASE || 'http://127.0.0.1:8000'

const messages = ref([])
const input = ref('')
const isLoading = ref(false)
const pendingApproval = ref(null)

const sessionId = ref(
  localStorage.getItem('agent_session_id') ||
  `session_${Date.now()}_${Math.random().toString(36).slice(2)}`
)
localStorage.setItem('agent_session_id', sessionId.value)

function newSession() {
  messages.value = []
  pendingApproval.value = null
  input.value = ''
  sessionId.value = `session_${Date.now()}_${Math.random().toString(36).slice(2)}`
  localStorage.setItem('agent_session_id', sessionId.value)
}

async function sendMessage() {
  if (!input.value.trim() || isLoading.value) return

  const userMsg = input.value
  messages.value.push({ role: 'user', content: userMsg })
  input.value = ''
  isLoading.value = true
  messages.value.push({ role: 'assistant', content: '思考中...' })

  try {
    const res = await fetch(`${API_BASE}/api/chat`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        message: userMsg,
        session_id: sessionId.value
      })
    })
    if (!res.ok) throw new Error(`HTTP error! status: ${res.status}`)
    const data = await res.json()
    handleResponse(data)
  } catch (e) {
    console.error(e)
    messages.value[messages.value.length - 1].content = '请求出错了。'
  } finally {
    isLoading.value = false
  }
}

function handleResponse(data) {
  if (data.need_approval) {
    pendingApproval.value = data.tool_calls
    messages.value[messages.value.length - 1].content = '等待人工审批...'
  } else {
    pendingApproval.value = null
    messages.value[messages.value.length - 1].content = data.reply || '没有返回内容'
  }
}

async function approve(approved) {
  if (!pendingApproval.value) return
  isLoading.value = true

  try {
    const res = await fetch(`${API_BASE}/api/approve`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ approved, session_id: sessionId.value })
    })

    if (!res.ok) throw new Error(`HTTP error! status: ${res.status}`)

    const contentType = res.headers.get('content-type') || ''

    if (contentType.includes('application/x-ndjson')) {
      const reader = res.body.getReader()
      const decoder = new TextDecoder()
      const aiIndex = messages.value.length - 1
      messages.value[aiIndex].content = ''
      pendingApproval.value = null

      while (true) {
        const { done, value } = await reader.read()
        if (done) break
        const chunk = decoder.decode(value, { stream: true })
        const lines = chunk.split('\n').filter(line => line.trim() !== '')
        for (const line of lines) {
          try {
            const data = JSON.parse(line)
            if (data.delta) {
              messages.value[aiIndex].content += data.delta
            }
          } catch (e) {}
        }
      }
    } else {
      const data = await res.json()
      handleResponse(data)
    }
  } catch (e) {
    console.error(e)
    messages.value[messages.value.length - 1].content = '审批请求出错了。'
  } finally {
    isLoading.value = false
  }
}
</script>

<template>
  <div class="chat-container">
    <div class="header">
      <h2>My AI Agent</h2>
      <button @click="newSession" class="new-session-btn">新会话</button>
    </div>

    <div class="messages">
      <div v-for="(msg, index) in messages" :key="index" :class="['message', msg.role]">
        <strong>{{ msg.role === 'user' ? '你' : 'AI' }}:</strong>
        <p>{{ msg.content }}</p>
      </div>
    </div>

    <div v-if="pendingApproval" class="approval-box">
      <p>AI 想调用以下工具：</p>
      <ul>
        <li v-for="(tc, i) in pendingApproval" :key="i">
          {{ tc.name }}，参数：{{ JSON.stringify(tc.args) }}
        </li>
      </ul>
      <button @click="approve(true)" :disabled="isLoading">批准</button>
      <button @click="approve(false)" :disabled="isLoading">拒绝</button>
    </div>

    <div class="input-area">
      <input v-model="input" @keyup.enter="sendMessage" placeholder="输入点啥..." :disabled="isLoading" />
      <button @click="sendMessage" :disabled="isLoading">
        {{ isLoading ? '思考中...' : '发送' }}
      </button>
    </div>
  </div>
</template>

<style>
.chat-container {
  max-width: 600px;
  margin: 40px auto;
  font-family: sans-serif;
}

.header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.new-session-btn {
  padding: 6px 12px;
  cursor: pointer;
}

.messages {
  border: 1px solid #ddd;
  padding: 15px;
  height: 400px;
  overflow-y: auto;
  border-radius: 8px;
  background: #fafafa;
  margin-bottom: 15px;
}

.message {
  margin-bottom: 15px;
}

.message.user {
  text-align: right;
}

.message.user p {
  background: #007bff;
  color: white;
  display: inline-block;
  padding: 8px 12px;
  border-radius: 8px;
  margin: 5px 0;
}

.message.assistant p {
  background: #e9ecef;
  display: inline-block;
  padding: 8px 12px;
  border-radius: 8px;
  margin: 5px 0;
}

.approval-box {
  border: 1px solid #f0ad4e;
  background: #fff8e1;
  padding: 12px;
  border-radius: 8px;
  margin-bottom: 15px;
}

.approval-box button {
  margin-right: 10px;
  padding: 6px 14px;
  cursor: pointer;
}

.input-area {
  display: flex;
  gap: 10px;
}

.input-area input {
  flex: 1;
  padding: 12px;
  border: 1px solid #ccc;
  border-radius: 4px;
}

.input-area button {
  padding: 12px 24px;
  background: #007bff;
  color: white;
  border: none;
  border-radius: 4px;
  cursor: pointer;
}

.input-area button:disabled {
  background: #ccc;
}
</style>