<template>
  <section class="evidence-panel" data-testid="report-evidence-panel">
    <h3>报告候选批次与证据采纳</h3>
    <p class="page-desc">
      评价报告读取候选批次并逐条校验证据版本与海域归属；草稿内剔除待核记录，已受理选项可直接完成报告提交，发布后证据冻结。
    </p>

    <form class="analysis-form" @submit.prevent="loadReport">
      <label>
        报告 id
        <input v-model.number="reportId" data-testid="report-evidence-id" type="number" required />
      </label>
      <button class="btn" data-testid="load-report-evidence" type="submit">读取报告</button>
    </form>

    <p v-if="errorMessage" class="error-text" data-testid="report-evidence-error">{{ errorMessage }}</p>

    <template v-if="evidence">
      <article class="stat-card" data-testid="report-summary">
        <span class="stat-label">{{ evidence.报告标题 }}（{{ evidence.评价海域 }}）</span>
        <strong>状态：{{ evidence.报告状态 }} {{ evidence.证据冻结 ? '· 证据已冻结' : '· 草稿可调整' }}</strong>
      </article>

      <h4>已收下的排查证据（每份具备唯一记录身份与可查归属）</h4>
      <table class="data-table">
        <thead>
          <tr>
            <th>证据编号</th><th>记录身份</th><th>所属海域</th><th>排查地址</th>
            <th>疑似来源</th><th>采纳版本</th><th v-if="!evidence.证据冻结">实时核对</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="item in evidence.证据" :key="item.record_id" :data-testid="`report-evidence-row-${item.record_id}`">
            <td>{{ item.证据编号 }}</td>
            <td>{{ item.record_id }}</td>
            <td>{{ item.所属海域 }}</td>
            <td>{{ item.排查地址 || '—' }}</td>
            <td>{{ item.疑似来源 || '—' }}</td>
            <td>v{{ item.入批版本 }}</td>
            <td v-if="!evidence.证据冻结" :data-state="liveState(item.record_id)">
              {{ liveState(item.record_id) }}
            </td>
          </tr>
          <tr v-if="!evidence.证据.length">
            <td :colspan="evidence.证据冻结 ? 6 : 7" class="empty-state">暂无已受理证据</td>
          </tr>
        </tbody>
      </table>
      <p v-if="evidence.证据冻结" class="selection-hint" data-testid="frozen-note">
        已发布报告展示发布时冻结的原排查地址和来源，后续排查区域调整不影响本报告旧证据。
      </p>

      <template v-if="!evidence.证据冻结">
        <h4>候选批次</h4>
        <div v-for="batch in batches" :key="batch.id" class="stat-card" :data-testid="`report-batch-${batch.id}`">
          <div class="batch-head">
            <strong>批次 #{{ batch.id }} · {{ batch.状态 }}</strong>
            <span>
              共{{ batch.统计.证据总数 }}份，已受理{{ batch.统计.已受理 }}，
              待核{{ batch.统计.待核 }}，跨海域拒收{{ batch.统计.跨海域拒收 }}
            </span>
          </div>
          <ul class="batch-items">
            <li v-for="item in batch.items" :key="item.record_id" :data-state="item.核对状态">
              {{ item.snapshot.证据编号 }}（记录{{ item.record_id }}，{{ item.snapshot.所属海域 }}）—
              {{ item.核对状态 }}，{{ item.可继续采用 ? '可继续采用' : '需重新核对' }}
            </li>
          </ul>
          <div class="page-actions">
            <button
              class="btn primary"
              type="button"
              :data-testid="`adopt-batch-${batch.id}`"
              @click="adopt(batch.id)"
            >
              采纳本批次（草稿内剔除待核）
            </button>
            <button
              class="btn"
              type="button"
              :data-testid="`recheck-report-batch-${batch.id}`"
              @click="recheck(batch.id)"
            >
              重新核对
            </button>
          </div>
        </div>
        <p v-if="!batches.length" class="empty-state">该报告还没有候选批次，请到污染源排查页勾选后提交。</p>
      </template>
      <p v-if="message" class="selection-hint" data-testid="report-adopt-message">{{ message }}</p>
    </template>
  </section>
</template>

<script setup lang="ts">
import { ref } from 'vue'

import {
  adoptCandidates,
  getReportEvidence,
  listReportBatches,
  recheckBatch,
} from '@/api/evidence'
import type { CandidateBatch, ReportEvidence } from '@/data/types'

const reportId = ref<number | null>(null)
const evidence = ref<ReportEvidence | null>(null)
const batches = ref<CandidateBatch[]>([])
const message = ref('')
const errorMessage = ref('')

function liveState(recordId: number): string {
  const hit = evidence.value?.实时核对.find((item) => item.record_id === recordId)
  return hit?.核对状态 ?? '待核'
}

async function loadReport() {
  if (reportId.value == null) return
  errorMessage.value = ''
  message.value = ''
  try {
    evidence.value = await getReportEvidence(reportId.value)
    const payload = await listReportBatches(reportId.value)
    batches.value = payload.batches
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '报告证据读取失败'
  }
}

async function adopt(batchId: number) {
  if (reportId.value == null) return
  errorMessage.value = ''
  try {
    const result = await adoptCandidates(reportId.value, batchId, true)
    message.value = result.message
    await loadReport()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '采纳失败'
  }
}

async function recheck(batchId: number) {
  errorMessage.value = ''
  try {
    const result = await recheckBatch(batchId)
    message.value = result.message
    if (reportId.value != null) await loadReport()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '重新核对失败'
  }
}
</script>

<style scoped>
.evidence-panel {
  background: #fff;
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 14px;
  margin: 14px 0;
}
.batch-head {
  display: flex;
  justify-content: space-between;
  gap: 8px;
  flex-wrap: wrap;
}
.batch-items {
  margin: 8px 0;
  padding-left: 18px;
  font-size: 13px;
}
.selection-hint {
  font-size: 12px;
  color: var(--muted);
}
[data-state='已变更待核'] {
  color: #b42318;
  font-weight: 600;
}
[data-state='已受理'] {
  color: #027a48;
}
</style>
