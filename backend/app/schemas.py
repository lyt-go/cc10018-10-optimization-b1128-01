"""通用接口契约；模块字段由领域服务持有，不再为每个模块复制一份模型类。"""
from __future__ import annotations

from typing import Any, Generic, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class PageResult(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int = 1
    size: int = 20


class ActionResult(BaseModel):
    ok: bool
    message: str
    entry: dict[str, Any] | None = None


class EntryPayload(BaseModel):
    values: dict[str, Any] = Field(default_factory=dict)
    remark: str | None = None


class ActionPayload(BaseModel):
    action: str
    remark: str | None = None


class CandidateBatchPayload(BaseModel):
    """报告员把筛选时实际勾选的排查记录提交为报告候选批次。"""
    report_id: int
    record_ids: list[int] = Field(default_factory=list)


class RecheckPayload(BaseModel):
    """对候选批次内已变更的证据发起重新核对。"""
    record_ids: list[int] = Field(default_factory=list)


class CorrectionPayload(BaseModel):
    """调查员对已提交/已确认的排查记录补交迟到更正。"""
    values: dict[str, Any] = Field(default_factory=dict)


class AdoptCandidatesPayload(BaseModel):
    """评价报告采纳候选批次；待核/已变更证据默认在草稿内剔除。"""
    batch_id: int
    drop_pending: bool = True
