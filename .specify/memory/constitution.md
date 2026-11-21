<!--
Sync Impact Report
==================
Version change: (template, unversioned) → 1.0.0
Bump rationale: 首次制定，將範本佔位符全部替換為專案具體原則，視為初版 MAJOR 1.0.0。

Modified principles (template placeholder → new title):
- [PRINCIPLE_1_NAME] → I. 核心功能完整性
- [PRINCIPLE_2_NAME] → II. 搶答公平性與資訊隔離
- [PRINCIPLE_3_NAME] → III. 伺服器端為時間權威
- [PRINCIPLE_4_NAME] → IV. 動態匯入匯出
- [PRINCIPLE_5_NAME] → V. 活動結果匯出

Added sections:
- VI. 機敏資料保護
- VII. 技術棧
- VIII. PlantUML 設計優先 (Design-First with PlantUML)（使用者提供條文，逐字保留）
- IX. 本機模擬
- X. 人工與自動雙重驗證
- XI. 子功能拆分
- 開發工作流程（取代 [SECTION_2_NAME]）
- 品質關卡（取代 [SECTION_3_NAME]）

Removed sections: 無

Templates reviewed (read at runtime, not modified by this command):
- .specify/templates/plan-template.md — Constitution Check 會在執行期讀取本文件 ✅
- .specify/templates/spec-template.md — 無需修改 ✅
- .specify/templates/tasks-template.md — 無需修改 ✅

Follow-up TODOs: 無
-->

# Vibe Coding 課堂搶答系統 Constitution

## Core Principles

### I. 核心功能完整性

系統必須完整實現「老師」與「學生」兩種角色，任一角色的功能缺漏即視為未完成。

- 老師端必須能夠：
  - 匯入 Guided Notes 題目；
  - 開啟與結束搶答；
  - 檢視作答狀況與結果；
  - 將確認後的勝出答案匯出，並寫回原 Guided Notes 對應的填空格。
- 學生端必須能夠：
  - 作答；
  - 以組別為單位送出答案；
  - 於搶答結束後檢視結果。

**理由**：本系統的價值在於串起「出題 → 搶答 → 判定 → 回填講義」的完整課堂流程，
任何一段缺失都會使流程無法閉環。

### II. 搶答公平性與資訊隔離

- 搶答結束前，學生**不得**看到其他組別的答案、作答狀況、提交順位或對錯。
  此限制必須在伺服器端強制執行，不得僅依賴前端隱藏。
- 答案一經送出即**不可撤回或修改**。
- 各題預設以最早提交的組別為「候選勝出組」；老師可於搶答結束後改選勝出組，
  或將該題標記為「無人答對」。
- 所有使用者（老師與全部學生）所處的活動階段必須同步，
  任何使用者不得停留在與伺服器狀態不一致的階段而繼續操作。

**理由**：搶答的公信力建立在「看不到別人、改不了自己、大家同一時刻同一階段」之上。

### III. 伺服器端為時間權威

- 提交順位**必須**以伺服器接收的先後為準。
- **不得**採用、信任或參考用戶端回報的時間戳記來決定順位。
- 同一題的提交必須以可確定、可重現的方式排序（伺服器端單一來源）。

**理由**：用戶端時鐘可被竄改或存在偏差，唯有伺服器時間能保證判定公平。

### IV. 動態匯入匯出

- **嚴禁**在程式碼或設定中寫死 Guided Notes 的儲存格位置、列號、欄號或固定版面假設。
- 必須依 Guided Notes 的實際內容**動態辨識**題號與填空位置，匯入與匯出（回填）皆適用。
- 匯入後的題數必須與原表單一致；若辨識結果與原表單不符，必須明確回報而非靜默略過。

**理由**：驗收時會使用另一份格式不同的 Guided Notes，寫死位置的實作必然失敗。

### V. 活動結果匯出

- 系統必須提供活動結果的 **CSV 匯出**功能。
- 匯出內容必須能反映老師最終確認的判定結果（含改選勝出組與「無人答對」之標記）。

**理由**：CSV 為通用格式，便於老師存檔、計分與後續分析。

### VI. 機敏資料保護

- **不得**在文件、程式碼、設定檔、測試資料或 repo 歷史中洩漏密碼、金鑰、權杖或任何機敏資料。
- 存放機敏資料的檔案（如 `.env`、憑證、金鑰檔）必須列入 `.gitignore`。
- 例外：僅限本機示範用的固定老師帳密不屬於機敏資料，可出現在文件或設定中，
  但**必須**在文件中明確註明「僅供本機示範使用」。

**理由**：課程規定不得洩漏機敏資料；示範帳密需明確標示，避免被誤用於真實環境。

### VII. 技術棧

- 前端：**React**。
- 後端：**Python FastAPI**。
- Java 僅用於執行 PlantUML 產生圖表，**不屬於**應用程式技術棧，
  應用程式碼不得依賴 Java。
- 引入其他主要框架或語言前，必須先修訂本 constitution。

**理由**：統一技術棧以降低整合風險，並讓計畫與實作階段有明確依循。

### VIII. PlantUML 設計優先 (Design-First with PlantUML)

原則 8：圖表生成 (Diagram Generation)
名稱：PlantUML 設計優先 (Design-First with PlantUML)
規則：

- 規格制定階段 (Specification Phase)：在 speckit.specify 階段，必須使用 PlantUML 語法生成組件圖 (Component diagram)、類別圖 (Class diagram) 和時序圖 (Sequence diagram)。這些圖表檔案 (.puml) 必須儲存在 ./diagrams/ 目錄中。
- 產物生成 (Artifact Generation)：檔案建立後，必須使用 PlantUML CLI (java -jar plantuml.jar "./diagrams/*.puml") 將所有 .puml 檔案轉換為 PNG 圖片，且輸出的圖片必須儲存在相同的目錄中。
- 規劃階段 (Planning Phase)：speckit.plan 階段必須將這些圖表作為主要藍圖，用以生成應用程式的架構與組件。
- 實作階段 (Implementation Phase)：在 speckit.implement 階段完成程式碼生成後，必須執行驗證步驟，以確保最終的程式碼與圖表完全一致。

### IX. 本機模擬

- 系統只需在本機運行與示範，**不需**架設對外伺服器、雲端部署或公開網域。
- 多位使用者（老師與多組學生）的情境以本機多個瀏覽器分頁或視窗模擬。

**理由**：課程範圍聚焦於功能與流程正確性，避免部署相關的額外複雜度。

### X. 人工與自動雙重驗證

- 每個子功能必須具備 AI 自動驗證（自動化測試）。
- 除自動測試外，每個子功能**必須**另有人工驗證流程：
  明列可由人逐步操作的驗證步驟與預期結果，並記錄驗證結果。
- 自動測試全數通過但人工驗證未完成者，不得視為該子功能已完成。

**理由**：自動測試難以完全涵蓋多人同步、畫面呈現與講義回填等情境，需由人工確認實際行為。

### XI. 子功能拆分

- 系統功能必須拆分為可獨立交付的子功能。
- 每個子功能必須各自擁有 `spec.md`、`plan.md` 與 `tasks.md`。
- 子功能之間的相依關係必須在各自的 spec 或 plan 中明確記載。

**理由**：小範圍的子功能便於逐步規格化、實作與驗證，降低一次性大改的風險。

## 開發工作流程

- 每個子功能依序經過：`/speckit-specify` → `/speckit-clarify`（視需要）→
  `/speckit-plan` → `/speckit-tasks` → `/speckit-implement`。
- `/speckit-specify` 階段依原則 VIII 產出 `.puml` 與對應 PNG；
  圖表檔名應能辨識所屬子功能，以免不同子功能的圖表互相覆蓋。
- `.puml` 與產生的 `.png` 皆須納入版本控制；`plantuml.jar` 不進 repo。
- 帳號、組別代碼、畫面配置等具體流程細節屬於各子功能的 spec，不寫入本 constitution。

## 品質關卡

- **規格關卡**：spec 必須涵蓋老師與學生兩種角色的相關情境（原則 I），
  且已產出原則 VIII 要求的三種圖表與 PNG。
- **計畫關卡**：plan 的 Constitution Check 必須逐條檢核本文件原則；
  任何違反必須在 plan 中說明理由並取得同意。
- **實作關卡**：完成前必須同時通過——
  - 自動化測試；
  - 程式碼與圖表一致性驗證（原則 VIII）；
  - 人工驗證流程（原則 X）；
  - 機敏資料檢查：repo 中無密碼、金鑰等機敏資料（原則 VI）。

## Governance

- 本 constitution 優先於其他開發慣例與文件；衝突時以本文件為準。
- 修訂程序：修訂須以書面（修改本檔）提出，說明變更內容與理由，
  並更新版本號與 Last Amended 日期；受影響的 spec、plan、tasks 須一併檢視。
- 版本規則採語意化版本：
  - MAJOR：移除原則或重新定義原則，造成不相容的治理變更；
  - MINOR：新增原則或章節，或實質擴充既有規範；
  - PATCH：措辭釐清、錯字修正等不影響語意的調整。
- 原則 VIII 之條文依專案決議逐字保留，修訂時不得改寫其文字，除非經明確決議變更該原則。
- 合規檢查：每個子功能的 plan 與實作完成時，皆須檢核是否符合本文件全部原則。

**Version**: 1.0.0 | **Ratified**: 2026-11-21 | **Last Amended**: 2026-11-21
