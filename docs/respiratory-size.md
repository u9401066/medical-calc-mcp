# 一口氣有多大？把實測容積換算到成人預測體重

<!-- key-document -->
<!-- demo -->

同樣是 400 mL，除以實重和除以預測體重（PBW）回答的問題不同。成人 `ideal_body_weight` 回傳 Devine 體重顯示值及未取整的 PBW。已記錄的病人端潮氣量 VT 可換算為 mL/kg PBW。沒有量測就留空。體型無法辨認肺或胸壁順應性、阻力、肺容積或麻醉藥攝取。

**哪些欄位實際改變分母？**

```mermaid
flowchart LR
    A["成人身高 cm"] --> C["PBW，kg"]
    B["原公式分層 sex"] --> C
    A --> E["BMI"]
    D["實重 kg"] --> E
    C --> F["VT 除以未取整 PBW"]
    G["病人端實測 VT，mL"] --> F
    C --> H["顯示 IBW 至 0.1 kg"]
```

## 同一個計算入口

MCP `calculate` 的 `tool_id` 為 `ideal_body_weight`。REST 使用 `POST /api/v1/calculate/ideal_body_weight`。兩者的 `params` 都是下列一列。REST 在 `result.component_scores` 回傳明細，MCP 在 `component_scores` 回傳。輸入均使用 JSON 數字，性別分層例外。

| 參數 | 來源與規則 |
| --- | --- |
| `height_cm` | 實測身高，沿用計算器的 100–250 cm 輸入範圍 |
| `sex` | 原始公式的 `male` 或 `female`。不明時停止，不從其他特徵推測 |
| `actual_weight_kg` | 選填 20–500 kg，只影響 BMI、實重比較及調整體重 |
| `delivered_tidal_volume_ml` | 選填正的有限成人病人端 VT，單位 mL。不可拿機器的設定量冒充 |

[ARDS Network 2008 年協定第 1 頁](https://www.ardsnet.org/files/ventilator_protocol_2008-07.pdf)的身高式為 `PBW = b + 2.3 × (height_cm / 2.54 − 60)`，b 分別為 50、45.5 kg。以原始英吋式計算，使用浮點數、不做中間取整。0.91 是近似換算。`predicted_body_weight_kg` 和 `delivered_ml_per_kg_pbw` 保留計算精度。僅顯示 IBW 時四捨至小數一位，同距取偶。`bmi_kg_per_m2` 用 kg 除以公尺平方。參見[原始試驗](https://pubmed.ncbi.nlm.nih.gov/10793162/)及[體重式沿革](https://pubmed.ncbi.nlm.nih.gov/10981254/)。

**什麼情況應該停止或留空？**

```mermaid
flowchart TD
    A["成人測量值"] --> B{"單位、分層、數值合格嗎"}
    B -->|否| C["停止計算"]
    B -->|是| D{"顯示體重為正嗎"}
    D -->|否| C
    D -->|是| E{"有實測 VT 嗎"}
    E -->|否| F["保留 PBW，標準化量留空"]
    E -->|是| G["以未取整 PBW 換算"]
```

輸入介面範圍只作格式防護。對極端身高、非成人、身高不可靠或其他未驗證族群，不推廣原始研究的適用範圍。本計算不選擇呼吸器設定或藥物劑量。

## 本機重現

[兩筆合成輸入](../scripts/respiratory-size.json)共用高度與 VT。以下用本機 pre-commit 將 1–24 列交給同一個行程內 MCP，任一列不合就整批拒收。只投影出量測欄位。`git hook run pre-commit -- --respiratory-size` 另檢查英吋錨點、負例和 REST 一致性。

```sh
git hook run --to-stdin=scripts/respiratory-size.json pre-commit -- \
  --respiratory-size-stdin 2>&1 | jq '{formula_version,score}'
```

![實際 MCP 計算結果，兩組實重的 BMI 不同而潮氣量標準化值相同](../docs_site/assets/screenshots/respiratory-size.png)

兩列的 BMI 各約 24.22、38.06，PBW 同為 65.94 kg，400 mL 同為約 6.07 mL/kg PBW。此例只驗算術。氣道壓與氣體輸送在 ClinicalRuleBench 另依力學、實際通氣及灌流假設計算。
