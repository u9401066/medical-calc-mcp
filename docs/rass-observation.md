# 一筆 RASS 能支持哪些結論？

<!-- key-document -->
<!-- demo -->

`rass` 接受已依 Richmond Agitation-Sedation Scale 評估並記錄的整數 −5 到 +4。它保留原分數，提供類別與成人 CAM-ICU 在覺醒程度上的先決條件。不能依一次有無動作、EEG、麻醉藥濃度、OAA/S、MOAA/S 或模擬結果替人填 RASS。

**資料經過哪些工具，還是同一份來源？**

```mermaid
flowchart LR
    A["原始 RASS 評估"] --> B["rass_score"]
    B --> C["MCP 或 REST"]
    C --> D["RASS 類別"]
    C --> E["覺醒條件"]
    D --> F["交接時保留原來源"]
    E --> F
    G["只有二元反應"] --> H["缺少量表，停止"]
```

## 量表與評估流程

採 [CAM-ICU The Complete Training Manual 2016-08-31](https://www.icudelirium.org/resource-downloads/cam-icu-training-manual) 第 6、12 頁。依此版，−4 與 −5 暫緩，−3 至 +4 達到覺醒程度的條件。手冊亦指出有些場域採較嚴格的門檻，需另記所用規約。即使 `cam_icu_arousal_met` 為 true，仍需有可判讀的其他評估。不能由這個欄位推定譫妄、主觀經驗、事後回憶或麻醉深度目標。

**遇到缺值、不同規約和評估受限時怎麼處理？**

```mermaid
flowchart TD
    A{"有記錄且可判讀嗎"} -->|否| B["留作未知"]
    A -->|是| C{"是合法整數 RASS 嗎"}
    C -->|否| D["拒收，禁止轉型補分"]
    C -->|是| E{"RASS ≥ −3"}
    E -->|否| F["依本規約暫緩 CAM-ICU"]
    E -->|是| G["另查場域規約、可評估性和其他特徵"]
```

## 本機重播

在本庫完成安裝，使用 `.githooks`。以下是合成分數，透過實際 MCP `calculate` 取得精簡回覆。`git hook run` 會把工具輸出送到標準錯誤串流，先檢查返回碼。固定入口只讀一個欄位，拒收重複鍵、額外欄位和超過 128 bytes 的內容。

```sh
f=$(mktemp)
printf '%s\n' '{"rass_score":-3}' >"$f"
git hook run --to-stdin="$f" pre-commit -- --rass-observation-stdin 2>&1 | jq .score
```

![MCP 讀回已記錄的 RASS −3 和覺醒條件](../docs_site/assets/screenshots/rass-observation.png)

一般 MCP 呼叫為 `calculate` 傳入 `{"tool_id":"rass","params":{"rass_score":-3}}`。REST 請求在 `/api/v1/calculate/rass` 傳入相同的 `params`。兩者的 `component_scores` 都有 `basis=recorded_rass`。精簡入口輸出 [score 契約](../agent-contract.json)的 payload。宿主需另保存輸入雜湊、確切軟體 commit、量表版本、採集及報告時間、來源與限制。同次評估生成的分數與原描述只能計一次，皆無法校時。

RASS 原始來源為 [Sessler 等，2002](https://pubmed.ncbi.nlm.nih.gov/12421743/) 和 [Ely 等，2003](https://pubmed.ncbi.nlm.nih.gov/12799407/)。本介面驗證的是分數解讀與格式，沒有重做臨床效度研究。
