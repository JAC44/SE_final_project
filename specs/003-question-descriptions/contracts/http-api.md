# HTTP API Contract: 子功能 2 補充（題目敘述）

端點不變：`GET /api/questions/import-status` 的 `current` 與 `POST /api/questions/import` 的 200 回應都是 `ImportSummary`，皆需老師 token。
錯誤代碼、狀態碼與訊息完全沿用 `specs/002-guided-notes-import/contracts/http-api.md`；**本補充不新增錯誤**。

## `ImportSummary`（新版，以題組版範本為例）

```json
{
  "title": "計算機概論基礎 學習單",
  "questionCount": 4,
  "answerCellCount": 6,
  "questions": [
    {
      "number": "1",
      "answerCells": ["學習單!G5", "學習單!G6"],
      "answerCellDetails": [
        { "cell": "學習單!G5", "description": "根據文章第一段，小明升級的電腦「大腦」硬體，其英文簡稱是什麼？", "descriptionTruncated": false },
        { "cell": "學習單!G6", "description": "而他安裝的 Windows 負責管理電腦的軟硬體資源，這種系統軟體統稱為什麼？", "descriptionTruncated": false }
      ]
    },
    { "number": "2", "answerCells": ["學習單!G8", "學習單!G9"], "answerCellDetails": [ "…同上格式…" ] },
    { "number": "3", "answerCells": ["學習單!G11"], "answerCellDetails": [ "…" ] },
    { "number": "4", "answerCells": ["學習單!G13"], "answerCellDetails": [ "…" ] }
  ],
  "layouts": [
    {
      "sheetName": "學習單", "headerRow": 4, "numberColumn": "B", "answerColumn": "G",
      "descriptionColumn": "C", "detectedBy": "HEADER"
    }
  ],
  "importedAt": "2026-11-23T09:30:00Z"
}
```

## 欄位規則

| 欄位 | 規則 |
|------|------|
| `answerCells` | 不變（`工作表!儲存格`，題內順序） |
| `answerCellDetails` | 必有；長度與順序同 `answerCells`；`answerCellDetails[i].cell == answerCells[i]` |
| `answerCellDetails[].description` | 純文字；可為 `""`；換行以 `\n` 表示；最多 500 字；不含任何格式或標記 |
| `answerCellDetails[].descriptionTruncated` | 原文超過 500 字時為 `true` |
| `layouts[].descriptionColumn` | 欄字母；沒有敘述欄（含備援辨識）為 `null` |

- JSON 序列化會跳脫字串中的特殊字元；前端只把 `description` 當文字顯示（research D6）。
- 學生 token 呼叫這兩個端點仍回 403 `FORBIDDEN`（不變）。
