import { request } from './client'
import type { ActionResult, CandidateBatch, ReportEvidence } from '@/data/types'

async function readJson<T>(response: Response): Promise<T> {
  const payload = (await response.json()) as T & { detail?: string }
  if (!response.ok) {
    throw new Error(payload.detail ?? `接口返回 ${response.status}，操作未生效`)
  }
  return payload
}

/** 报告员把实际勾选的排查记录提交为报告候选批次（服务端按记录 id 去重）。 */
export async function createCandidateBatch(
  reportId: number,
  recordIds: number[],
): Promise<ActionResult & { entry: CandidateBatch }> {
  const response = await request('/api/evidence-workflow/candidate-batches', {
    method: 'POST',
    body: JSON.stringify({ report_id: reportId, record_ids: recordIds }),
  })
  return readJson(response)
}

export async function getCandidateBatch(batchId: number): Promise<CandidateBatch> {
  const response = await request(`/api/evidence-workflow/candidate-batches/${batchId}`)
  return readJson<CandidateBatch>(response)
}

export async function listReportBatches(reportId: number): Promise<{ batches: CandidateBatch[] }> {
  const response = await request(
    `/api/evidence-workflow/reports/${reportId}/candidate-batches`,
  )
  return readJson(response)
}

/** 迟到更正落地后重新核对批次内证据。 */
export async function recheckBatch(
  batchId: number,
  recordIds: number[] = [],
): Promise<ActionResult & { entry: CandidateBatch }> {
  const response = await request(
    `/api/evidence-workflow/candidate-batches/${batchId}/recheck`,
    { method: 'POST', body: JSON.stringify({ record_ids: recordIds }) },
  )
  return readJson(response)
}

/** 调查员提交迟到更正，证据版本自增。 */
export async function correctPollutionRecord(
  recordId: number,
  values: Record<string, string>,
): Promise<ActionResult> {
  const response = await request(
    `/api/evidence-workflow/pollution-records/${recordId}/correction`,
    { method: 'POST', body: JSON.stringify({ values }) },
  )
  return readJson(response)
}

/** 评价报告采纳候选批次，待核证据在草稿内剔除。 */
export async function adoptCandidates(
  reportId: number,
  batchId: number,
  dropPending = true,
): Promise<ActionResult> {
  const response = await request(
    `/api/evidence-workflow/reports/${reportId}/adopt`,
    {
      method: 'POST',
      body: JSON.stringify({ batch_id: batchId, drop_pending: dropPending }),
    },
  )
  return readJson(response)
}

export async function getReportEvidence(reportId: number): Promise<ReportEvidence> {
  const response = await request(
    `/api/evidence-workflow/reports/${reportId}/evidence`,
  )
  return readJson<ReportEvidence>(response)
}
