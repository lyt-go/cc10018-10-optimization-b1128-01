"""污染源排查领域服务。

在通用骨架之外承担证据稳定性职责：
- 「所属海域」是排查记录的海域归属，按报告评价海域做严格相等过滤，
  同样叫「入海口」的不同海域记录不能跨区域绑定；
- 「排查地址」固化排查现场地址，报告采用后由报告侧留存快照，
  后续调整排查区域不会改动已经发布报告里的旧证据；
- 「证据版本」随迟到更正自增，候选批次据此判断已勾选证据是否仍然可采用。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.store import store

# 迟到更正允许修改的证据字段；海域归属本身不允许通过更正跨区改动。
CORRECTABLE_FIELDS = ("排查区域", "污染类型", "疑似来源", "污染程度", "排查地址", "备注说明")
SEA_FIELD = "所属海域"
ADDRESS_FIELD = "排查地址"
VERSION_FIELD = "证据版本"
HISTORY_FIELD = "证据变更"


class PollutionSourceService(BaseModuleService):
    MODULE = "pollution_source"
    ENTITY = "排查记录"
    OPERATION_TERM = "开始排查"
    LIST_FIELDS = [
        "排查区域", "污染类型", "疑似来源", "污染程度", "排查人员", "排查日期",
        "排查状态", "备注说明", SEA_FIELD, ADDRESS_FIELD,
    ]
    REQUIRED_FIELDS = ["排查区域", "污染类型", "疑似来源", SEA_FIELD]
    STATUS_ORDER = ["待排查", "排查中", "已提交", "待核对", "已确认"]
    ACTION_RULES = {"开始排查": "排查中", "提交结果": "已提交", "确认来源": "已确认"}
    NEGATIVE_ACTIONS = []

    def list_entries(
        self,
        *,
        filters: dict[str, str] | None = None,
        keyword: str | None = None,
        status: str | None = None,
        page: int = 1,
        size: int = 20,
    ) -> tuple[list[dict[str, Any]], int]:
        rows = list(store.rows(self.MODULE))
        for field, expected in (filters or {}).items():
            if field not in self.LIST_FIELDS:
                continue
            if field == SEA_FIELD:
                # 海域归属采用严格相等：同名「入海口」必须按所属海域区分，
                # 不能因为名称包含关系被别的报告海域捞走。
                rows = [row for row in rows if str(row.get(field, "")).strip() == expected.strip()]
            else:
                rows = [
                    row for row in rows
                    if expected.casefold() in str(row.get(field, "")).casefold()
                ]
        if keyword and self.LIST_FIELDS:
            field = self.LIST_FIELDS[0]
            rows = [row for row in rows if keyword.casefold() in str(row.get(field, "")).casefold()]
        if status:
            rows = [row for row in rows if row.get("status") == status]
        total = len(rows)
        start = (page - 1) * size
        return rows[start:start + size], total

    def create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        entry, missing = super().create_entry(values)
        if entry is None:
            return entry, missing
        entry[SEA_FIELD] = values.get(SEA_FIELD, "")
        entry[ADDRESS_FIELD] = values.get(ADDRESS_FIELD, "")
        entry[VERSION_FIELD] = 1
        entry[HISTORY_FIELD] = []
        return entry, []

    def correct_record(
        self, entry_id: int, values: dict[str, Any]
    ) -> tuple[dict[str, Any] | None, str]:
        """调查员补交迟到更正：固化旧值到变更历史并自增证据版本。

        海域归属不允许借更正跨区调整，避免证据被悄悄挪到别的评价海域。
        """
        entry = store.find(self.MODULE, entry_id)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
        changes: dict[str, Any] = {}
        for field in CORRECTABLE_FIELDS:
            if field not in values:
                continue
            new_value = str(values.get(field) or "").strip()
            if new_value and new_value != str(entry.get(field, "")):
                changes[field] = {"旧值": entry.get(field, ""), "新值": new_value}
                entry[field] = new_value
        if not changes:
            return entry, "更正内容与现有排查证据一致，证据版本未变化"
        entry.setdefault(HISTORY_FIELD, []).append({
            "版本": int(entry.get(VERSION_FIELD, 1)),
            "变更": changes,
        })
        entry[VERSION_FIELD] = int(entry.get(VERSION_FIELD, 1)) + 1
        # 证据已经变动，原先核对过的结论失效，需要重新核对后才能再被报告采用。
        entry["status"] = "待核对"
        entry["pending"] = True
        entry["排查状态"] = "待核对"
        return entry, f"{self.ENTITY}{entry_id}迟到更正已受理，证据版本升至{entry[VERSION_FIELD]}，待重新核对"

    @staticmethod
    def sea_of(entry: dict[str, Any]) -> str:
        return str(entry.get(SEA_FIELD, "")).strip()
