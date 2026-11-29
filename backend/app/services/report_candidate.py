"""报告候选批次服务：把报告员实际勾选的排查证据固化为可核对的批次。

设计要点（对应证据稳定性要求）：
- 批次只按排查记录的唯一 id 收证据，翻页期间重复提交、翻回上一页再次勾选，
  同一条记录只计入一次；
- 每条证据带海域归属和入批时的证据版本快照，跨评价海域的绑定直接拒绝；
- 调查员随后补交迟到更正使证据版本前进时，批次项标记为「已变更待核」，
  报告员能看出原勾选是否还能继续采用；
- 候选批次独立于 18 个通用业务模块存放，不进入通用资源仓库。
"""
from __future__ import annotations

from typing import Any

from app.services.pollution_source import (
    ADDRESS_FIELD,
    HISTORY_FIELD,
    SEA_FIELD,
    VERSION_FIELD,
    PollutionSourceService,
)
from app.store import store

# 候选项核对状态
STATE_PENDING = "待核"
STATE_ADOPTED = "已受理"
STATE_STALE = "已变更待核"
STATE_REJECTED = "海域不符"

# 候选批次整体状态
BATCH_DRAFT = "待确认"
BATCH_CONFIRMED = "已确认"
BATCH_USED = "已采纳"


class ReportCandidateService:
    MODULE = "report_candidate"

    def __init__(self) -> None:
        self._batches: list[dict[str, Any]] = []
        self._seq = 0

    # ---- 内部工具 ----
    def _next_id(self) -> int:
        self._seq += 1
        return self._seq

    def _find_batch(self, batch_id: int) -> dict[str, Any] | None:
        for batch in self._batches:
            if batch["id"] == batch_id:
                return batch
        return None

    @staticmethod
    def _snapshot(record: dict[str, Any]) -> dict[str, Any]:
        """入批快照：连同当时的地址、来源、版本一起冻结。"""
        return {
            "record_id": int(record["id"]),
            "证据编号": f"PS-{int(record['id']):04d}",
            SEA_FIELD: record.get(SEA_FIELD, ""),
            "排查区域": record.get("排查区域", ""),
            ADDRESS_FIELD: record.get(ADDRESS_FIELD, ""),
            "污染类型": record.get("污染类型", ""),
            "疑似来源": record.get("疑似来源", ""),
            "污染程度": record.get("污染程度", ""),
            "排查人员": record.get("排查人员", ""),
            "入批版本": int(record.get(VERSION_FIELD, 1)),
            "入批状态": record.get("status", ""),
        }

    @staticmethod
    def _evaluate(item: dict[str, Any], record: dict[str, Any] | None, report_sea: str) -> str:
        if record is None:
            return STATE_STALE
        if PollutionSourceService.sea_of(record) != report_sea:
            return STATE_REJECTED
        if int(record.get(VERSION_FIELD, 1)) != int(item["snapshot"]["入批版本"]):
            return STATE_STALE
        return STATE_ADOPTED

    def refresh_batch(self, batch: dict[str, Any]) -> dict[str, Any]:
        """按排查记录的最新现状重算每个候选项的核对状态。"""
        report = store.find("assessment_report", batch["report_id"])
        report_sea = str(report.get("评价海域", "")).strip() if report else batch["评价海域"]
        for item in batch["items"]:
            record = store.find("pollution_source", item["record_id"])
            item["核对状态"] = self._evaluate(item, record, report_sea)
            if record is not None:
                item["当前版本"] = int(record.get(VERSION_FIELD, 1))
                item["当前状态"] = record.get("status", "")
                item["可继续采用"] = item["核对状态"] == STATE_ADOPTED
            else:
                item["当前版本"] = None
                item["当前状态"] = "记录缺失"
                item["可继续采用"] = False
        accepted = [i for i in batch["items"] if i["核对状态"] == STATE_ADOPTED]
        pending = [i for i in batch["items"] if i["核对状态"] in (STATE_PENDING, STATE_STALE)]
        rejected = [i for i in batch["items"] if i["核对状态"] == STATE_REJECTED]
        batch["统计"] = {
            "证据总数": len(batch["items"]),
            "已受理": len(accepted),
            "待核": len(pending),
            "跨海域拒收": len(rejected),
        }
        return batch

    # ---- 对外能力 ----
    def create_batch(
        self, report_id: int, record_ids: list[int]
    ) -> tuple[dict[str, Any] | None, str]:
        report = store.find("assessment_report", report_id)
        if report is None:
            return None, f"评价报告 {report_id} 不存在，无法建立候选批次"
        if report.get("status") == "已发布":
            return None, "报告已发布，证据已经冻结，不能再接收新的排查证据"
        report_sea = str(report.get("评价海域", "")).strip()

        # 同一报告草稿的重复提交只接收一份：按记录 id 去重，翻回上一页重复勾选无效。
        unique_ids: list[int] = []
        seen: set[int] = set()
        for raw in record_ids:
            rid = int(raw)
            if rid in seen:
                continue
            seen.add(rid)
            unique_ids.append(rid)

        items: list[dict[str, Any]] = []
        cross_sea: list[dict[str, Any]] = []
        missing: list[int] = []
        for rid in unique_ids:
            record = store.find("pollution_source", rid)
            if record is None:
                missing.append(rid)
                continue
            snapshot = self._snapshot(record)
            if PollutionSourceService.sea_of(record) != report_sea:
                cross_sea.append({"record_id": rid, SEA_FIELD: snapshot[SEA_FIELD]})
                continue
            items.append({
                "record_id": rid,
                "snapshot": snapshot,
                "核对状态": STATE_PENDING,
                "当前版本": snapshot["入批版本"],
                "当前状态": snapshot["入批状态"],
                "可继续采用": False,
            })

        # 跨区域绑定一律拒绝，整单不收，迫使报告员按评价海域重新筛选。
        if cross_sea:
            detail = "、".join(
                f"记录{x['record_id']}归属{x[SEA_FIELD]}" for x in cross_sea
            )
            return None, f"跨海域绑定被拒绝：报告评价海域为「{report_sea}」，{detail}"

        batch = {
            "id": self._next_id(),
            "report_id": report_id,
            "评价海域": report_sea,
            "报告标题": report.get("报告标题", ""),
            "items": items,
            "状态": BATCH_DRAFT,
            "统计": {},
        }
        self._batches.append(batch)
        self.refresh_batch(batch)
        dup_count = len(record_ids) - len(unique_ids)
        note = f"候选批次{batch['id']}已建立，去重{dup_count}次重复勾选" if dup_count else \
            f"候选批次{batch['id']}已建立"
        if missing:
            note += f"；{len(missing)}条记录不存在已跳过"
        return batch, note

    def get_batch(self, batch_id: int) -> dict[str, Any] | None:
        batch = self._find_batch(batch_id)
        if batch is None:
            return None
        return self.refresh_batch(batch)

    def list_for_report(self, report_id: int) -> list[dict[str, Any]]:
        batches = [b for b in self._batches if b["report_id"] == report_id]
        return [self.refresh_batch(b) for b in batches]

    def recheck(
        self, batch_id: int, record_ids: list[int]
    ) -> tuple[dict[str, Any] | None, str]:
        """重新核对批次内的证据；只重新核对当前已变更/待核的项。"""
        batch = self._find_batch(batch_id)
        if batch is None:
            return None, f"候选批次 {batch_id} 不存在"
        targets = {int(rid) for rid in record_ids} or {
            item["record_id"] for item in batch["items"]
        }
        report = store.find("assessment_report", batch["report_id"])
        report_sea = str(report.get("评价海域", "")).strip() if report else batch["评价海域"]
        refreshed = 0
        for item in batch["items"]:
            if item["record_id"] not in targets:
                continue
            record = store.find("pollution_source", item["record_id"])
            item["核对状态"] = self._evaluate(item, record, report_sea)
            if record is not None:
                item["当前版本"] = int(record.get(VERSION_FIELD, 1))
                item["当前状态"] = record.get("status", "")
                item["snapshot"]["入批版本"] = int(record.get(VERSION_FIELD, 1))
                item["snapshot"]["入批状态"] = record.get("status", "")
                item["snapshot"]["排查区域"] = record.get("排查区域", "")
                item["snapshot"][ADDRESS_FIELD] = record.get(ADDRESS_FIELD, "")
                item["snapshot"]["疑似来源"] = record.get("疑似来源", "")
            item["可继续采用"] = item["核对状态"] == STATE_ADOPTED
            refreshed += 1
        self.refresh_batch(batch)
        return batch, f"候选批次{batch_id}已重新核对{refreshed}条证据"

    def mark_confirmed(self, batch_id: int) -> None:
        batch = self._find_batch(batch_id)
        if batch is not None and batch["状态"] == BATCH_DRAFT:
            batch["状态"] = BATCH_CONFIRMED

    def mark_used(self, batch_id: int) -> None:
        batch = self._find_batch(batch_id)
        if batch is not None:
            batch["状态"] = BATCH_USED


report_candidate_service = ReportCandidateService()
