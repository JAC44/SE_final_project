# Specification Quality Checklist: 子功能 2 — 老師匯入 Guided Notes 題目

**Purpose**: Validate specification completeness and quality before proceeding to planning
**Created**: 2026-11-22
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

## Constitution Alignment

- [x] 原則 I：老師「匯入 Guided Notes 題目」功能完整涵蓋（含重新匯入）
- [x] 原則 IV：嚴禁寫死儲存格位置（FR-008～FR-012 只依表頭文字與表單結構）、題數＝題號數並與表單一致（FR-014）、
      記錄每個作答格位置供寫回（FR-016）；另需一份欄位與表頭不同的測試表單驗證（SC-002）
- [x] 原則 VI：服務帳戶金鑰不進 repo、由環境變數指定路徑、缺少時明確提示（FR-023～FR-025）；`samples/` 範本經確認無個資
- [x] 原則 VIII：已更新 `system-component.puml`、`sf2-class.puml`、`sf2-sequence.puml`，並以
      `java -jar plantuml.jar "./diagrams/*.puml"` 轉為同目錄 PNG
- [x] 原則 IX：只在本機運行，不架設對外伺服器；外部依賴為 Google Sheets API（讀取／寫回）與 Google Drive API（只讀中繼資料，確認編輯權限）
- [x] 原則 XI：子功能 2 獨立擁有規格目錄，並列出與子功能 1、3、5 的相依

## Notes

- 第 1 次驗證：「No [NEEDS CLARIFICATION] markers remain」未通過（FR-008 題號、FR-009 填空兩項待釐清）。
- 第 2 次驗證（2026-11-22，依使用者回答與兩份助教範本更新）：全部通過。
  - 題號：獨立題號格，支援 `1`、`1.`、`Q1`、`第1題` 與縱向合併（FR-010）。
  - 作答格：依「作答欄（表頭文字，備援為題號區域最右欄）＋題號涵蓋列範圍」辨識，不依內容（FR-008、FR-009、FR-011、FR-012）。
  - 題組改為支援：一題可有多個作答格，題數＝題號數；先前「每題一個填空」「題組小題當獨立題目」的決定作廢。
  - 新增錯誤類別「此檔案不是 Google 試算表」：範本為 .xlsx，上傳雲端硬碟後若未轉成 Google 試算表就無法以 Sheets 讀取。
  - 原 SC-008（人工抽查填空位置）併入 SC-001、SC-002，改以逐格比對預期位置驗收。
- 「Google Sheets」「服務帳戶」「環境變數」為使用者明定的外部系統與安全要求，不視為實作選型；Google 套件與解析演算法留待 `/speckit-plan`。
- 「需要編輯權限」的檢查（FR-007）是合理延伸：子功能 5 必須寫回，於匯入時先確認可避免最後一刻才失敗。
