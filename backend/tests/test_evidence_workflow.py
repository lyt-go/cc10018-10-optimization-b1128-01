"""排查证据工作流测试：筛选稳定性、候选批次、迟到更正与报告证据冻结。

场景对应业务要求：
- 黄海放足两页，报告员在第一页勾选后翻页，翻页期间新增/更正不重复送审；
- 黄海、东海各有一条同名「长江入海口」，按报告评价海域严格归属过滤，
  跨区域绑定整单拒绝；
- 调查员补交同海域迟到更正后，原勾选能否继续采用要能直接看出来；
- 评价报告读取候选批次，草稿内剔除待核记录，已受理选项可直接完成提交；
- 已发布报告保留原排查地址和来源快照，后续排查区域调整不改旧证据；
- 重复提交按记录身份去重，翻回上一页也不能让同一条记录再次计入。
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)

# 种子数据里的固定记录身份
HH_ESTUARY = 6      # 黄海侧「长江入海口」
HH_OTHER = 7        # 黄海胶州湾
DH_ESTUARY = 14     # 东海侧同名「长江入海口」
PUBLISHED_REPORT = 1
PAGE_SIZE = 10


def _make_report(sea: str = "黄海", title: str | None = None) -> int:
    payload = {
        "values": {
            "报告标题": title or f"{sea}证据流程测试报告",
            "监测周期": "2026-09",
            "评价海域": sea,
        }
    }
    resp = client.post("/api/assessment_report", json=payload)
    assert resp.status_code == 200 and resp.json()["ok"] is True
    return resp.json()["entry"]["id"]


class TestPollutionFilterStability:
    """筛选与分页：严格海域归属、同名入海口区分、两页数据稳定。"""

    def test_huanghai_fills_two_pages(self):
        resp = client.get(f"/api/pollution_source?所属海域=黄海&size={PAGE_SIZE}")
        data = resp.json()
        assert data["total"] > PAGE_SIZE, "黄海排查记录要放足两页"
        page1_ids = [item["id"] for item in data["items"]]
        page2 = client.get(
            f"/api/pollution_source?所属海域=黄海&size={PAGE_SIZE}&page=2").json()
        page2_ids = [item["id"] for item in page2["items"]]
        assert page1_ids and page2_ids
        # 翻页后两页记录身份互不重叠，不会把同一证据再次送审。
        assert not set(page1_ids) & set(page2_ids)

    def test_same_named_estuary_separated_by_sea(self):
        for sea, expected in (("黄海", HH_ESTUARY), ("东海", DH_ESTUARY)):
            resp = client.get(f"/api/pollution_source?所属海域={sea}")
            estuaries = [
                item["id"] for item in resp.json()["items"]
                if item["排查地址"] == "长江入海口"
            ]
            assert estuaries == [expected], f"{sea}只能看到本海域的同名入海口记录"

    def test_sea_filter_is_strict_not_fuzzy(self):
        """严格相等过滤：查询黄海不得把东海记录模糊带出来。"""
        resp = client.get("/api/pollution_source?所属海域=黄海")
        seas = {item["所属海域"] for item in resp.json()["items"]}
        assert seas == {"黄海"}

    def test_new_record_during_paging_does_not_repeat_checked_evidence(self):
        """翻页期间同海域新增记录，第一页已核对的证据不会重复出现在第二页。"""
        before = client.get(
            f"/api/pollution_source?所属海域=黄海&size={PAGE_SIZE}").json()
        first_page_ids = [item["id"] for item in before["items"]]
        # 模拟翻页期间调查员新增一条同海域排查记录。
        created = client.post("/api/pollution_source", json={"values": {
            "排查区域": "黄海近岸", "污染类型": "油类污染", "疑似来源": "新增航船泄漏",
            "所属海域": "黄海", "排查地址": "翻页期间新增的临时排查点",
        }}).json()["entry"]
        page2 = client.get(
            f"/api/pollution_source?所属海域=黄海&size={PAGE_SIZE}&page=2").json()
        page2_ids = [item["id"] for item in page2["items"]]
        # 新记录追加在列表尾部，落在第二页；第一页已核对的记录身份保持不变。
        assert created["id"] in page2_ids
        assert not set(first_page_ids) & set(page2_ids), "翻页后已核对记录不得重复计入"
        after_first = client.get(
            f"/api/pollution_source?所属海域=黄海&size={PAGE_SIZE}").json()
        assert [item["id"] for item in after_first["items"]] == first_page_ids


class TestCandidateBatch:
    """候选批次：去重、跨海域拒绝、唯一记录身份。"""

    def test_duplicate_submission_keeps_single_evidence(self):
        report_id = _make_report(title="重复提交去重报告")
        # 同一条记录反复提交、模拟翻回上一页再次勾选。
        resp = client.post("/api/evidence-workflow/candidate-batches", json={
            "report_id": report_id,
            "record_ids": [HH_ESTUARY, HH_ESTUARY, HH_OTHER, HH_ESTUARY],
        })
        assert resp.status_code == 200
        batch = resp.json()["entry"]
        ids = [item["record_id"] for item in batch["items"]]
        assert ids == [HH_ESTUARY, HH_OTHER]
        assert len(ids) == len(set(ids)), "每份排查证据在同一批次内只能有一个身份"
        assert "去重" in resp.json()["message"]

    def test_cross_sea_binding_rejected_whole_order(self):
        report_id = _make_report(title="跨海域绑定拒绝报告")
        resp = client.post("/api/evidence-workflow/candidate-batches", json={
            "report_id": report_id,
            "record_ids": [HH_ESTUARY, DH_ESTUARY],
        })
        assert resp.status_code == 400
        assert "跨海域绑定被拒绝" in resp.json()["detail"]
        # 整单拒收：该报告下不应留下任何候选批次。
        batches = client.get(
            f"/api/evidence-workflow/reports/{report_id}/candidate-batches").json()
        assert batches["batches"] == []

    def test_east_sea_report_rejects_huanghai_record(self):
        report_id = _make_report(sea="东海", title="东海报告拒收黄海证据")
        resp = client.post("/api/evidence-workflow/candidate-batches", json={
            "report_id": report_id, "record_ids": [HH_ESTUARY],
        })
        assert resp.status_code == 400
        assert "归属黄海" in resp.json()["detail"]

    def test_each_evidence_has_unique_identity_and_attribution(self):
        report_id = _make_report(title="证据身份与归属报告")
        resp = client.post("/api/evidence-workflow/candidate-batches", json={
            "report_id": report_id, "record_ids": [HH_ESTUARY, HH_OTHER],
        })
        batch = resp.json()["entry"]
        codes = [item["snapshot"]["证据编号"] for item in batch["items"]]
        assert len(codes) == len(set(codes))
        for item in batch["items"]:
            assert item["snapshot"]["所属海域"] == "黄海"
            assert item["snapshot"]["排查地址"]
            assert item["snapshot"]["入批版本"] >= 1

    def test_empty_selection_rejected(self):
        report_id = _make_report(title="空勾选报告")
        resp = client.post("/api/evidence-workflow/candidate-batches", json={
            "report_id": report_id, "record_ids": [],
        })
        assert resp.status_code == 400


class TestLateCorrection:
    """迟到更正：证据版本前进、原勾选状态可辨、重新核对后恢复。"""

    def test_correction_marks_batch_item_stale(self):
        report_id = _make_report(title="迟到更正状态报告")
        batch = client.post("/api/evidence-workflow/candidate-batches", json={
            "report_id": report_id, "record_ids": [HH_ESTUARY, HH_OTHER],
        }).json()["entry"]
        batch_id = batch["id"]
        # 筛选停在第二页时，调查员对第一页勾选过的同海域记录提交迟到更正。
        correction = client.post(
            f"/api/evidence-workflow/pollution-records/{HH_ESTUARY}/correction",
            json={"values": {"疑似来源": "港口加油作业泄漏-迟到更正"}},
        )
        assert correction.status_code == 200
        assert correction.json()["entry"]["证据版本"] >= 2
        assert correction.json()["entry"]["status"] == "待核对"

        refreshed = client.get(
            f"/api/evidence-workflow/candidate-batches/{batch_id}").json()
        by_id = {item["record_id"]: item for item in refreshed["items"]}
        assert by_id[HH_ESTUARY]["核对状态"] == "已变更待核"
        assert by_id[HH_ESTUARY]["可继续采用"] is False
        # 未被更正的另一条勾选仍然可直接采用。
        assert by_id[HH_OTHER]["核对状态"] == "已受理"
        assert by_id[HH_OTHER]["可继续采用"] is True

    def test_recheck_restores_adoptable_state(self):
        report_id = _make_report(title="重新核对恢复报告")
        batch = client.post("/api/evidence-workflow/candidate-batches", json={
            "report_id": report_id, "record_ids": [HH_ESTUARY],
        }).json()["entry"]
        client.post(
            f"/api/evidence-workflow/pollution-records/{HH_ESTUARY}/correction",
            json={"values": {"污染程度": "中等"}},
        )
        resp = client.post(
            f"/api/evidence-workflow/candidate-batches/{batch['id']}/recheck",
            json={"record_ids": [HH_ESTUARY]},
        )
        item = next(i for i in resp.json()["entry"]["items"] if i["record_id"] == HH_ESTUARY)
        assert item["核对状态"] == "已受理"
        assert item["可继续采用"] is True

    def test_correction_keeps_history_and_cannot_change_sea(self):
        record = client.post("/api/pollution_source", json={"values": {
            "排查区域": "黄海", "污染类型": "有机污染", "疑似来源": "更正前来源",
            "所属海域": "黄海", "排查地址": "更正历史专用地址",
        }}).json()["entry"]
        rid = record["id"]
        client.post(f"/api/evidence-workflow/pollution-records/{rid}/correction",
                    json={"values": {"疑似来源": "更正后来源", "所属海域": "东海"}})
        latest = client.get(f"/api/pollution_source/{rid}").json()
        assert latest["疑似来源"] == "更正后来源"
        # 海域归属不在可更正字段内，不能借迟到更正跨区挪动证据。
        assert latest["所属海域"] == "黄海"
        assert latest["证据变更"], "旧值必须留在变更历史里可追溯"


class TestReportAdoption:
    """评价报告采纳：草稿剔除待核、受理后可提交、身份唯一。"""

    def test_adopt_drops_pending_and_keeps_accepted(self):
        report_id = _make_report(title="采纳剔除待核报告")
        batch = client.post("/api/evidence-workflow/candidate-batches", json={
            "report_id": report_id, "record_ids": [HH_ESTUARY, HH_OTHER],
        }).json()["entry"]
        client.post(
            f"/api/evidence-workflow/pollution-records/{HH_ESTUARY}/correction",
            json={"values": {"疑似来源": "采纳前再次更正"}},
        )
        resp = client.post(
            f"/api/evidence-workflow/reports/{report_id}/adopt",
            json={"batch_id": batch["id"], "drop_pending": True},
        )
        assert resp.status_code == 200
        assert "剔除1份" in resp.json()["message"]
        evidence = client.get(
            f"/api/evidence-workflow/reports/{report_id}/evidence").json()
        ids = [item["record_id"] for item in evidence["证据"]]
        assert ids == [HH_OTHER], "待核记录在草稿内剔除，只收下已受理证据"

    def test_accepted_evidence_allows_report_submission(self):
        report_id = _make_report(title="受理后直接提交报告")
        batch = client.post("/api/evidence-workflow/candidate-batches", json={
            "report_id": report_id, "record_ids": [HH_OTHER],
        }).json()["entry"]
        client.post(
            f"/api/evidence-workflow/reports/{report_id}/adopt",
            json={"batch_id": batch["id"]},
        )
        # 已受理选项进入报告后，正常状态流转可以直接完成提交。
        action = client.post(
            f"/api/assessment_report/{report_id}/actions",
            json={"action": "提交报告"},
        )
        assert action.status_code == 200 and action.json()["ok"] is True
        assert action.json()["entry"]["status"] == "已提交"

    def test_adopted_evidence_identities_unique(self):
        report_id = _make_report(title="同草稿证据唯一身份报告")
        for ids in ([HH_ESTUARY], [HH_ESTUARY, HH_OTHER]):
            batch = client.post("/api/evidence-workflow/candidate-batches", json={
                "report_id": report_id, "record_ids": list(ids),
            }).json()["entry"]
            client.post(
                f"/api/evidence-workflow/reports/{report_id}/adopt",
                json={"batch_id": batch["id"]},
            )
        evidence = client.get(
            f"/api/evidence-workflow/reports/{report_id}/evidence").json()["证据"]
        ids = [item["record_id"] for item in evidence]
        assert len(ids) == len(set(ids)), "同一次草稿受理中每份证据身份唯一"

    def test_published_report_keeps_frozen_snapshot(self):
        before = client.get(
            f"/api/evidence-workflow/reports/{PUBLISHED_REPORT}/evidence").json()
        assert before["证据冻结"] is True
        frozen_address = before["证据"][0]["排查地址"]
        frozen_source = before["证据"][0]["疑似来源"]
        # 发布之后排查区域再调整，旧证据快照不变。
        client.post(
            f"/api/evidence-workflow/pollution-records/1/correction",
            json={"values": {"排查区域": "黄海调整后的新排查区域"}},
        )
        after = client.get(
            f"/api/evidence-workflow/reports/{PUBLISHED_REPORT}/evidence").json()
        assert after["证据冻结"] is True
        assert after["证据"][0]["排查地址"] == frozen_address
        assert after["证据"][0]["疑似来源"] == frozen_source
        # 已发布报告不能再采纳新批次。
        resp = client.post(
            f"/api/evidence-workflow/reports/{PUBLISHED_REPORT}/adopt",
            json={"batch_id": 999},
        )
        assert resp.status_code == 400 and "冻结" in resp.json()["detail"]

    def test_report_without_evidence_cannot_publish(self):
        report_id = _make_report(title="无证据不得发布报告")
        resp = client.post(
            f"/api/assessment_report/{report_id}/actions",
            json={"action": "发布报告"},
        )
        assert resp.json()["ok"] is False
        assert "证据" in resp.json()["message"]


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
