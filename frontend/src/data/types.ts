/** 纯前端数据层的公共类型：与全栈版后端返回的结构保持一致，换回后端时页面不用改。 */

export type EntryRow = {
  id: number
  status: string
  pending: boolean
  abnormal: boolean
  [field: string]: string | number | boolean | null | unknown[] | Record<string, unknown>
}

export type ModuleMeta = {
  key: string
  name: string
  entity: string
  desc: string
  fields: string[]
  statuses: string[]
  actions: string[]
  actionTargets: Record<string, string>
  metrics: string[]
}

export type PageResult = {
  items: EntryRow[]
  total: number
  page: number
  size: number
}

export type ActionResult = {
  ok: boolean
  message: string
  entry?: EntryRow | CandidateBatch | Record<string, unknown>
}

export type CandidateItem = {
  record_id: number
  snapshot: {
    record_id: number
    证据编号: string
    所属海域: string
    排查区域: string
    排查地址: string
    污染类型: string
    疑似来源: string
    污染程度: string
    排查人员: string
    入批版本: number
    入批状态: string
  }
  核对状态: '待核' | '已受理' | '已变更待核' | '海域不符'
  当前版本: number | null
  当前状态: string
  可继续采用: boolean
}

export type CandidateBatch = {
  id: number
  report_id: number
  评价海域: string
  报告标题: string
  状态: string
  统计: { 证据总数: number; 已受理: number; 待核: number; 跨海域拒收: number }
  items: CandidateItem[]
}

export type ReportEvidence = {
  report_id: number
  报告标题: string
  评价海域: string
  报告状态: string
  证据冻结: boolean
  证据批次: number | null
  证据: CandidateItem['snapshot'][]
  实时核对: { record_id: number; 核对状态: string; 当前版本?: number }[]
}

export type OverviewResult = {
  cards: { label: string; value: number }[]
  modules: { name: string; created: number; pending: number; abnormal: number }[]
}
