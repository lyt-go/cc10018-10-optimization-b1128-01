<template>
  <section class="evidence-panel" data-testid="pollution-evidence-panel">
    <h3>排查证据筛选与候选批次</h3>
    <p class="page-desc">
      勾选按记录 id 跨页保留，重复勾选同一条只计一份；候选批次按报告评价海域严格归属，跨海域绑定会被拒绝。
    </p>

    <form class="filter-bar" @submit.prevent="reload">
      <label class="filter-item">
        <span>所属海域（严格归属）</span>
        <input v-model="seaFilter" data-testid="evidence-sea-filter" placeholder="如：黄海" />
      </label>
      <label class="filter-item">
        <span>排查地址</span>
        <input v-model="addressFilter" data-testid="evidence-address-filter" placeholder="如：长江入海口" />
      </label>
      <button class="btn" data-testid="evidence-query" type="submit">查询</button>
      <span class="selection-hint" data-testid="selection-count">
        已跨页勾选 {{ selectedIds.length }} 条：{{ selectedIds.join('、') || '—' }}
      </span>
    </form>

    <table class="data-table">
      <thead>
        <tr>
          <th>勾选</th>
          <th>ID</th>
          <th>所属海域</th>
          <th>排查地址</th>
          <th>疑似来源</th>
          <th>证据版本</th>
          <th>当前状态</th>
          <th>操作</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="row in rows" :key="String(row.id)" :data-testid="`evidence-row-${row.id}`">
          <td>
            <input
              type="checkbox"
              :value="row.id"
              :checked="isSelected(Number(row.id))"
              :data-testid="`evidence-check-${row.id}`"
              @change="toggleSelect(Number(row.id))"
            />
          </td>
          <td>{{ row.id }}</td>
          <td>{{ row.所属海域 }}</td>
          <td>{{ row.排查地址 || '—' }}</td>
          <td>{{ row.疑似来源 || '—' }}</td>
          <td>v{{ row.证据版本 }}</td>
          <td>{{ row.status }}</td>
          <td class="row-actions">
            <button class="link" type="button" :data-testid="`correction-${row.id}`" @click="openCorrection(row)">
              迟到更正
            </button>
          </td>
        </tr>
      </tbody>
    </table>

    <footer class="page-foot">
      <div class="pager">
        <button class="btn" type="button" :disabled="page <= 1" data-testid="evidence-prev" @click="goPage(page - 1)">
          上一页
        </button>
        <span data-testid="evidence-page-info">第 {{ page }} 页 / 共 {{ totalPages }} 页（{{ total }} 条）</span>
        <button class="btn" type="button" :disabled="page >= totalPages" data-testid="evidence-next" @click="goPage(page + 1)">
          下一页
        </button>
      </div>
    </footer>

    <form class="analysis-form" @submit.prevent="submitBatch">
      <label>
        交给报告（报告 id）
        <input v-model.number="reportId" data-testid="target-report-id" type="number" required />
      </label>
      <button class="btn primary" data-testid="submit-candidate" type="submit" :disabled="!selectedIds.length">
        把勾选项作为候选批次交给报告
      </button>
      <button class="btn ghost" type="button" data-testid="clear-selection" @click="selectedIds = []">
        清空勾选
      </button>
    </form>

    <p v-if="message" class="selection-hint" data-testid="evidence-message">{{ message }}</p>
    <p v-if="errorMessage" class="error-text" data-testid="evidence-error">{{ errorMessage }}</p>

    <div v-if="lastBatch" class="evidence-panel" data-testid="last-batch">
      <h4>候选批次 #{{ lastBatch.id }}（{{ lastBatch.评价海域 }}）— {{ lastBatch.状态 }}</h4>
      <table class="data-table">
        <thead>
          <tr><th>证据编号</th><th>记录身份</th><th>排查地址</th><th>入批版本</th><th>核对状态</th><th>能否继续采用</th></tr>
        </thead>
        <tbody>
          <tr v-for="item in lastBatch.items" :key="item.record_id" :data-testid="`batch-item-${item.record_id}`">
            <td>{{ item.snapshot.证据编号 }}</td>
            <td>{{ item.record_id }}</td>
            <td>{{ item.snapshot.排查地址 }}</td>
            <td>v{{ item.snapshot.入批版本 }} → v{{ item.当前版本 ?? '—' }}</td>
            <td :data-state="item.核对状态">{{ item.核对状态 }}</td>
            <td>{{ item.可继续采用 ? '可继续采用' : '需重新核对' }}</td>
          </tr>
        </tbody>
      </table>
      <button class="btn" type="button" data-testid="recheck-batch" @click="recheck">
        重新核对本批次
      </button>
    </div>

    <div v-if="correcting" class="modal-backdrop" data-testid="correction-modal">
      <form class="modal" @submit.prevent="sendCorrection">
        <h3>迟到更正：排查记录 {{ correcting.id }}</h3>
        <p class="page-desc">更正后证据版本自增、旧值入历史，已入批的勾选会变为「已变更待核」。</p>
        <label class="create-field">
          <span>疑似来源</span>
          <input v-model="correctionValues.疑似来源" :data-testid="`correct-source-${correcting.id}`" />
        </label>
        <label class="create-field">
          <span>污染程度</span>
          <input v-model="correctionValues.污染程度" placeholder="轻度/中等/严重" />
        </label>
        <label class="create-field">
          <span>排查地址</span>
          <input v-model="correctionValues.排查地址" />
        </label>
        <div class="page-actions">
          <button class="btn" type="button" @click="correcting = null">取消</button>
          <button class="btn primary" data-testid="submit-correction" type="submit">提交迟到更正</button>
        </div>
      </form>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import {
  correctPollutionRecord,
  createCandidateBatch,
  getCandidateBatch,
  recheckBatch,
} from '@/api/evidence'
import { listEntries } from '@/api/backend-service'
import type { CandidateBatch, EntryRow } from '@/data/types'

const PAGE_SIZE = 10
const rows = ref<EntryRow[]>([])
const total = ref(0)
const page = ref(1)
const seaFilter = ref('黄海')
const addressFilter = ref('')
const selectedIds = ref<number[]>([])
const reportId = ref<number | null>(null)
const lastBatch = ref<CandidateBatch | null>(null)
const message = ref('')
const errorMessage = ref('')
const correcting = ref<EntryRow | null>(null)
const correctionValues = ref<Record<string, string>>({})

const totalPages = computed(() => Math.max(1, Math.ceil(total.value / PAGE_SIZE)))

function isSelected(id: number): boolean {
  return selectedIds.value.includes(id)
}

function toggleSelect(id: number) {
  if (isSelected(id)) {
    selectedIds.value = selectedIds.value.filter((value) => value !== id)
  } else {
    // 按记录身份去重：翻回上一页重复勾选也不会让同一条记录再次计入。
    selectedIds.value = [...selectedIds.value, id]
  }
}

async function reload() {
  errorMessage.value = ''
  try {
    const filters: Record<string, string> = {}
    if (seaFilter.value.trim()) filters.所属海域 = seaFilter.value.trim()
    if (addressFilter.value.trim()) filters.排查地址 = addressFilter.value.trim()
    const payload = await listEntries('pollution_source', filters, page.value, PAGE_SIZE)
    rows.value = payload.items
    total.value = payload.total
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '排查记录读取失败'
  }
}

function goPage(target: number) {
  page.value = target
  void reload()
}

async function submitBatch() {
  if (reportId.value == null || !selectedIds.value.length) return
  errorMessage.value = ''
  message.value = ''
  try {
    const result = await createCandidateBatch(reportId.value, [...selectedIds.value])
    message.value = result.message
    lastBatch.value = result.entry
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '候选批次提交失败'
  }
}

async function recheck() {
  if (!lastBatch.value) return
  errorMessage.value = ''
  try {
    const result = await recheckBatch(lastBatch.value.id)
    lastBatch.value = result.entry
    message.value = result.message
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '重新核对失败'
  }
}

function openCorrection(row: EntryRow) {
  correcting.value = row
  correctionValues.value = {
    疑似来源: String(row.疑似来源 ?? ''),
    污染程度: String(row.污染程度 ?? ''),
    排查地址: String(row.排查地址 ?? ''),
  }
}

async function sendCorrection() {
  if (!correcting.value) return
  errorMessage.value = ''
  try {
    const result = await correctPollutionRecord(Number(correcting.value.id), correctionValues.value)
    message.value = result.message
    correcting.value = null
    await reload()
    if (lastBatch.value) {
      lastBatch.value = await getCandidateBatch(lastBatch.value.id)
    }
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '迟到更正失败'
  }
}

onMounted(reload)
</script>

<style scoped>
.evidence-panel {
  background: #fff;
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 14px;
  margin: 14px 0;
}
.selection-hint {
  font-size: 12px;
  color: var(--muted);
  align-self: center;
}
.pager {
  display: flex;
  gap: 10px;
  align-items: center;
}
[data-state='已变更待核'] {
  color: #b42318;
  font-weight: 600;
}
[data-state='已受理'] {
  color: #027a48;
}
</style>
