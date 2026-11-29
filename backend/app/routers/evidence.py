"""污染源排查→评价报告的证据工作流路由。

固定前缀 /api/evidence-workflow/*，在 main.py 中先于通用 /api/{module} 路由注册，
避免被动态路径抢先匹配。
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.schemas import (
    ActionResult,
    AdoptCandidatesPayload,
    CandidateBatchPayload,
    CorrectionPayload,
    RecheckPayload,
)
from app.services.assessment_report import AssessmentReportService
from app.services.pollution_source import PollutionSourceService
from app.services.report_candidate import report_candidate_service

router = APIRouter(prefix="/api/evidence-workflow", tags=["排查证据工作流"])


@router.post("/candidate-batches", response_model=ActionResult)
def create_candidate_batch(payload: CandidateBatchPayload) -> ActionResult:
    """报告员把实际勾选的排查记录作为报告候选批次提交。"""
    if not payload.record_ids:
        raise HTTPException(status_code=400, detail="候选批次至少要勾选一条排查记录")
    batch, message = report_candidate_service.create_batch(payload.report_id, payload.record_ids)
    if batch is None:
        # 跨海域绑定等硬性拒绝：整单不收，前端按 400 提示重新筛选。
        raise HTTPException(status_code=400, detail=message)
    return ActionResult(ok=True, message=message, entry=batch)


@router.get("/candidate-batches/{batch_id}")
def get_candidate_batch(batch_id: int) -> dict:
    batch = report_candidate_service.get_batch(batch_id)
    if batch is None:
        raise HTTPException(status_code=404, detail=f"候选批次 {batch_id} 不存在")
    return batch


@router.get("/reports/{report_id}/candidate-batches")
def list_report_batches(report_id: int) -> dict:
    return {"report_id": report_id, "batches": report_candidate_service.list_for_report(report_id)}


@router.post("/candidate-batches/{batch_id}/recheck", response_model=ActionResult)
def recheck_batch(batch_id: int, payload: RecheckPayload) -> ActionResult:
    """迟到更正落地后重新核对批次内证据，判断原勾选能否继续采用。"""
    batch, message = report_candidate_service.recheck(batch_id, payload.record_ids)
    if batch is None:
        raise HTTPException(status_code=404, detail=message)
    return ActionResult(ok=True, message=message, entry=batch)


@router.post("/pollution-records/{record_id}/correction", response_model=ActionResult)
def correct_pollution_record(record_id: int, payload: CorrectionPayload) -> ActionResult:
    """调查员对排查记录补交迟到更正，证据版本自增、旧值入历史。"""
    service = PollutionSourceService()
    entry, message = service.correct_record(record_id, payload.values)
    if entry is None:
        raise HTTPException(status_code=404, detail=message)
    return ActionResult(ok=True, message=message, entry=entry)


@router.post("/reports/{report_id}/adopt", response_model=ActionResult)
def adopt_candidates(report_id: int, payload: AdoptCandidatesPayload) -> ActionResult:
    """评价报告读取候选批次并校验实际收下的排查证据。"""
    service = AssessmentReportService()
    report, message = service.adopt_candidates(
        report_id, payload.batch_id, drop_pending=payload.drop_pending)
    if report is None:
        raise HTTPException(status_code=400, detail=message)
    return ActionResult(ok=True, message=message, entry=report)


@router.get("/reports/{report_id}/evidence")
def get_report_evidence(report_id: int) -> dict:
    """查看报告采用的排查证据；已发布报告返回冻结快照（原地址、原来源）。"""
    service = AssessmentReportService()
    evidence = service.get_evidence(report_id)
    if evidence is None:
        raise HTTPException(status_code=404, detail=f"报告档案 {report_id} 不存在或已归档")
    return evidence
