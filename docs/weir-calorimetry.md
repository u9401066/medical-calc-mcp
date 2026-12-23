# 同一穩定時間窗的間接熱量估計

<!-- key-document -->

`weir_calorimetry` 接收成人研究情境同一窗口的實測 **平均** 耗氧 VO₂ 和二氧化碳排出 VCO₂。只輸入體重無法使用本式。[Weir 1949，PMID 15394301](https://pubmed.ncbi.nlm.nih.gov/15394301/) 的非蛋白近似忽略尿氮修正。計算器標記 `needs_review`，尚無臨床驗證。

```mermaid
flowchart LR
    A["VO₂ 與 VCO₂ 均值"] --> B{"同一穩定時段與 STPD？"}
    B -->|否| X["停止計算"]
    B -->|是| C["簡化 Weir 式"]
    C --> D["外推 kcal/day"]
    C --> E["該段 kcal"]
    A --> F["氣道交換比 RER"]
```

| 輸入 | 定義 | 數值限制 |
| --- | --- | --- |
| `vo2_ml_stpd_min` | 氧攝取，mL STPD/min | 1–8000 |
| `vco2_ml_stpd_min` | CO₂ 排出，mL STPD/min | 1–8000 |
| `window_seconds` | 共同窗長，秒 | 1–86400 |
| `basis` | 由資料供應者確認條件 | `same_steady_window` |

數值範圍為輸入保護。穩態、量測校準、漏氣和體積基準要從來源另行確認。四欄都必填。拒絕非有限值、布林、毫升和公升混用的欄名。不做中間捨入。日率 `1.44 × (3.941 VO₂ + 1.106 VCO₂)` 的 1.44 來自每日分鐘數除以每公升毫升數。窗口能量為日率乘以秒數除以 86400。

```mermaid
flowchart TD
    W["量得氣體交換"] --> R["MedicalCalc 獨立對算"]
    W --> P["RootCause 檢查時窗、來源與干擾"]
    R --> H["CRB 對照可行假說"]
    P --> H
    F["供應受限或儲量改變"] --> U["無法識別潛在需求"]
    H --> U
```

氣道 RER 為 VCO₂/VO₂。肺和組織儲量改變時，RER 可能與組織呼吸商不同。供應限制下的低耗氧不足以判定低需求。計算結果沒有辨別體組成、建議營養目標或推斷因果的功能。

## 合成讀回

<!-- demo -->

使用[十分鐘範例](../examples/weir-window.json)，經本機 MCP `calculate` 取得結果。

```sh
git hook run --to-stdin=examples/weir-window.json pre-commit -- --weir-stdin 2>&1 | jq '.windows'
```

![MCP 讀回配對氣體的日率、同一時間窗的能量與呼吸交換比](../docs_site/assets/screenshots/weir.png)

VO₂ 250、VCO₂ 200 mL STPD/min 得 RER 0.8，換算約 1737.288 kcal/day。十分鐘內約 12.0645 kcal。若把窗口縮短一半，兩個平均率保持不變時，窗口能量會減半。
