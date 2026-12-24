# 定時尿量，先看收集窗，再看每公斤每小時

<!-- key-document -->

`timed_urine_output` v1 將成人尿袋兩次讀數和期間排空量換算成 mL/kg/h。這是量測端的區間平均。採用 [KDIGO 2012 AKI 指引 Table 2](https://kdigo.org/wp-content/uploads/2016/10/KDIGO-2012-AKI-Guideline-English.pdf#page=11) 的單位與時間語意。表中的分期另有持續時間和臨床前提。下列存量恆等式只處理完整收集，工具狀態為 `needs_review`。

## 哪一段有實際量到？

`start_ml` 和 `end_ml` 是同一袋或同一收集系統在兩個時點的存量，`emptied_ml` 包含中途已記錄的所有排空。每欄接受 0 到 100,000 mL。`window_seconds` 是這兩次量測相隔的秒數，範圍 1 至 604,800。報告傳送時間不計入。`weight_kg` 是另行記錄的參考體重，接受 20 至 500 kg。這些是工具輸入範圍。

```mermaid
flowchart LR
  K["腎臟排出"] --> L["膀胱與管路，可能延遲"]
  L --> B["尿袋起訖紀錄"]
  E["期間排空量"] --> V["進入尿袋的體積"]
  B --> V
  V --> R["同窗平均 mL/kg/h"]
  M["體重與收集秒數"] --> R
```

令 `V = end_ml − start_ml + emptied_ml`。輸出 `V × 3600 / (window_seconds × weight_kg)`，保留原始秒數、公斤、mL 與 mL/h。以十進位讀入計算，再回傳浮點值，沒有預先捨入。沒有排空才填 0。缺資料、漏液、灌洗未扣除或其他不明液體都不符合 `basis=complete_uncontaminated_collection`。

## 何時停止推論？

```mermaid
flowchart TD
  A["已知完整收集與有效體重？"] -->|否| B["停止，補原始紀錄"]
  A -->|是| C{"期末加排空量小於期初？"}
  C -->|是| B
  C -->|否| D["回傳區間平均及原始秒數"]
  D --> E["另查通暢、留置量與觀測時長"]
  E --> F["獨立審查分期條件"]
```

每小時是換算單位。11 秒的收集仍只有 11 秒。管路中途殘留、排空或受阻都可能讓收集量與同期腎臟排出量不同。單一平均值不確立持續少尿，空袋也無法單獨確立無尿。此工具不會自動呼叫 `kdigo_aki`。既有分期工具把持續至少 12 小時且小於 0.1 mL/kg/h 當作無尿的近似條件。指引表 2 的用語是無尿，並未指定這個近似值。對非零代理值結果另附提示，需獨立覆核。

## 合成範例

<!-- demo -->

[輸入](../examples/urine-window.json)包含兩筆合成觀測。第一筆從 120 mL 變成 45 mL，中間排空 300 mL，所以三小時共到袋 225 mL，體重 75 kg 時等於 1 mL/kg/h。第二筆只觀察 11 秒，0 是讀到的量。以下命令透過本機 MCP 的 `calculate` 讀回，並逐欄比對領域層。REST 用 `POST /api/v1/calculate/timed_urine_output`，單筆輸入放在 `params`，另檢查 `success`。

```bash
git hook run --to-stdin=examples/urine-window.json pre-commit -- \
  --urine-stdin 2>&1 | jq '.windows'
```

![定時收集量的 MCP 讀回，保留三小時與 11 秒的原始秒數及量到的零值](../docs_site/assets/screenshots/urine.png)
