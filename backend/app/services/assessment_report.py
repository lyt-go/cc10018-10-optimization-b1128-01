"""评价报告领域服务：读取报告候选批次并固化实际收下的排查证据。

- 采纳候选批次时逐条校验海域归属与证据版本，待核/已变更证据在草稿内剔除；
- 已受理的选项带着入批快照进入报告，报告发布后证据冻结；
- 已发布报告仍可查看原先采用的排查地址和疑似来源，
  之后排查区域怎么调整都不改旧证据。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.services.report_candidate import (
    STATE_ADOPTED,
    STATE_STALE,
    report_candidate_service,
)
from app.store import store

EVIDENCE_FIELD = "采纳证据"
EVIDENCE_BATCH_FIELD = "证据批次"
PUBLISHED_STATUS = "已发布"


class AssessmentReportService(BaseModuleService):
    MODULE = "assessment_report"
    ENTITY = "报告档案"
    OPERATION_TERM = "提交报告"
    LIST_FIELDS = ["报告标题", "监测周期", "评价海域", "环境等级", "主要结论", "编制人", "报告状态", "备注说明"]
    REQUIRED_FIELDS = ["报告标题", "监测周期", "评价海域"]
    STATUS_ORDER = ["编写中", "已提交", "已审定", "已发布"]
    ACTION_RULES = {"提交报告": "已提交", "审定通过": "已审定", "发布报告": "已发布"}
    NEGATIVE_ACTIONS = []

    def create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        entry, missing = super().create_entry(values)
        if entry is None:
            return entry, missing
        entry[EVIDENCE_FIELD] = []
        entry[EVIDENCE_BATCH_FIELD] = None
        return entry, []

    def run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        if action == "发布报告":
            report = store.find(self.MODULE, entry_id)
            if report is not None and not report.get(EVIDENCE_FIELD):
                return None, "报告没有已受理的排查证据，不能发布"
        entry, message = super().run_action(entry_id, action)
        if entry is not None and action == "发布报告":
            # 发布即冻结：快照留在报告内，后续排查区域/来源调整不影响旧证据。
            entry["证据冻结"] = True
        return entry, message

    def adopt_candidates(
        self, report_id: int, batch_id: int, drop_pending: bool = True
    ) -> tuple[dict[str, Any] | None, str]:
        report = store.find(self.MODULE, report_id)
        if report is None:
            return None, f"{self.ENTITY} {report_id} 不存在或已归档"
        if report.get("status") == PUBLISHED_STATUS:
            return None, "报告已发布，证据已经冻结，不能再采纳新批次"
        batch = report_candidate_service.get_batch(batch_id)
        if batch is None:
            return None, f"候选批次 {batch_id} 不存在"
        if batch["report_id"] != report_id:
            return None, "候选批次不属于该报告，跨报告采纳被拒绝"

        accepted: list[dict[str, Any]] = []
        dropped: list[dict[str, Any]] = []
        existing_ids = {int(e["record_id"]) for e in report.get(EVIDENCE_FIELD, [])}
        for item in batch["items"]:
            record_id = int(item["record_id"])
            if item["核对状态"] != STATE_ADOPTED:
                # 草稿内剔除待核/已变更/海域不符记录，等重新核对后再走下一批次。
                dropped.append({
                    "record_id": record_id,
                    "原因": item["核对状态"],
                    "当前版本": item.get("当前版本"),
                })
                continue
            if record_id in existing_ids:
                # 同一报告草稿重复受理同一份证据时只保留一份。
                continue
            accepted.append(dict(item["snapshot"]))
        report[EVIDENCE_FIELD] = [*report.get(EVIDENCE_FIELD, []), *accepted]
        report[EVIDENCE_BATCH_FIELD] = batch_id
        if accepted:
            report_candidate_service.mark_confirmed(batch_id)
            report_candidate_service.mark_used(batch_id)
        message = (
            f"报告已受理{len(accepted)}份排查证据（均带唯一记录身份），"
            f"剔除{len(dropped)}份待核/不符证据"
        )
        if not accepted and dropped:
            message = "候选批次没有可直接受理的证据，全部待核记录已在草稿内剔除"
        return report, message

    def get_evidence(self, report_id: int) -> dict[str, Any] | None:
        report = store.find(self.MODULE, report_id)
        if report is None:
            return None
        evidence = list(report.get(EVIDENCE_FIELD, []))
        # 已发布报告只回冻结快照；对仍在草稿的报告附上每条证据的最新核对结论。
        live_checks: list[dict[str, Any]] = []
        if report.get("status") != PUBLISHED_STATUS:
            for ev in evidence:
                record = store.find("pollution_source", int(ev["record_id"]))
                if record is None:
                    live_checks.append({"record_id": ev["record_id"], "核对状态": STATE_STALE})
                    continue
                same_version = int(record.get("证据版本", 1)) == int(ev["入批版本"])
                same_sea = str(record.get("所属海域", "")).strip() == str(
                    report.get("评价海域", "")).strip()
                live_checks.append({
                    "record_id": ev["record_id"],
                    "核对状态": STATE_ADOPTED if (same_version and same_sea) else STATE_STALE,
                    "当前版本": int(record.get("证据版本", 1)),
                })
        return {
            "report_id": report_id,
            "报告标题": report.get("报告标题", ""),
            "评价海域": report.get("评价海域", ""),
            "报告状态": report.get("status", ""),
            "证据冻结": bool(report.get("证据冻结", report.get("status") == PUBLISHED_STATUS)),
            "证据批次": report.get(EVIDENCE_BATCH_FIELD),
            "证据": evidence,
            "实时核对": live_checks,
        }
