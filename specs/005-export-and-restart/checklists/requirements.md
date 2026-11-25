# Specification Quality Checklist: 子功能 5 — 結果匯出與重新開始

**Purpose**: Validate specification completeness and quality before proceeding to planning
**Created**: 2026-11-25
**Feature**: [spec.md](../spec.md)

## Content Quality

- [x] No implementation details (languages, frameworks, APIs)
- [x] Focused on user value and business needs
- [x] Written for non-technical stakeholders
- [x] All mandatory sections completed

## Requirement Completeness

- [x] No [NEEDS CLARIFICATION] markers remain
- [x] Requirements are testable and unambiguous
- [x] Success criteria are measurable
- [x] Success criteria are technology-agnostic (no implementation details)
- [x] All acceptance scenarios are defined
- [x] Edge cases are identified
- [x] Scope is clearly bounded
- [x] Dependencies and assumptions identified

## Feature Readiness

- [x] All functional requirements have clear acceptance criteria
- [x] User scenarios cover primary flows
- [x] Feature meets measurable outcomes defined in Success Criteria
- [x] No implementation details leak into specification

## Notes

- 第 1 次驗證：15/16 通過；未通過項目為 3 個待釐清事項（User Story 3 情境 1 與情境 6、FR-003）。
- 第 2 次驗證（使用者回答後）：16/16 通過。
- 第 3 次驗證（依 OpenSpec 組回覆修訂重新開始）：16/16 通過。目前決定（記錄於 spec「Clarifications」）：
  - 重新開始只在「已結束」「結果已公布」；準備中、搶答中伺服器端拒絕；確認提示只有一則；
  - 保留組別設定（不回到 Group1–Group10）；老師維持登入；
  - 清除題目、匯入來源、作答、判定與標記、順位、匯出紀錄；回到「準備中」；
  - 學生維持在原組別、不被踢出（第 3 次驗證時為暫定）；
  - CSV 只列出有送出的組別。
- 第 4 次驗證（OpenSpec 組確認學生處理）：16/16 通過。學生維持在原本的組別、不被踢回加入畫面，身分（連線與 token）持續有效，收到階段變更與新畫面「準備中」——已與 OpenSpec 組對齊，**目前沒有任何暫定項目**。
- `/speckit-clarify`（2026-11-25）確認 5 點並寫入 spec，重新驗證仍為 16/16：寫回中斷時列出已寫入／未寫入並可重試、不自動還原（FR-016）；版面比對標準（FR-012）；匯出可並行、寫回單一且不長時間持有共用鎖、重新開始與寫回互斥（FR-018、FR-018a、FR-025）；CSV 檔名 `搶答結果_YYYYMMDD-HHmmss.csv` 與英數備援檔名（FR-009）；防公式注入套用所有文字欄位、無數字例外（FR-007、FR-008）。
- Dependencies 中的「Google Sheets API／Drive API」為外部系統依賴的名稱（與子功能 2 相同寫法），不視為實作細節。
- 以合理預設寫入 Assumptions、未標記待釐清的決定：匯出與寫回只在「結果已公布」開放；防公式注入以單引號前置；CSV 不含題目敘述；作答格內文字改變不算版面改變。
- Items marked incomplete require spec updates before `/speckit-clarify` or `/speckit-plan`
