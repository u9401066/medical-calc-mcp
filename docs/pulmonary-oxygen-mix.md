# 肺內血流混合如何影響動脈氧含量和氧輸送？

<!-- key-document -->

`pulmonary_oxygen_mix`（`pulmonary-oxygen-mix-v1`）適用於成人研究中同一時點、同一氧含量定義的兩股血流。呼叫端須確認混合點沒有儲存、額外來源或再循環。使用動態模擬時，取混合處立即出口。不可用經過運輸和儲存的其他動脈池或延遲的指尖 SpO₂ 代替。

## 混合血流與獨立比對值來自哪裡？

```mermaid
flowchart TD
    A["交換末端血 Cc"] --> M["依血流比例混合"]
    B["混合靜脈血 Cv"] --> M
    S["假設分流比例 s"] --> M
    M --> P["預測出口含量"]
    P --> R["供給值減預測值"]
    C["供給的出口 Ca"] --> R
    C --> D["配合同一流量計算 DO₂"]
```

[文獻公式 12、15、20](https://pmc.ncbi.nlm.nih.gov/articles/PMC10916277/)的共同前提是以氧含量和體積流量做質量平衡。上游自行選定一致的氧結合常數，須納入溶解氧。此工具不由血氣、血紅素或飽和度推算氧含量。

| 必要欄位 | 支援的研究輸入 |
| --- | --- |
| `basis` | `synchronized_two_stream`，明確聲明兩股流量及氧含量已同步 |
| `flow_l_min` | 總血流 Q，0.000001 至 50 L/min |
| `shunt_fraction` | s，0 至 1 的分數 |
| `capillary_ml_dl`、`arterial_ml_dl` | Cc、Ca，0.000001 至 50 mL STPD/dL |
| `venous_ml_dl` | Cv，0 至 Cc mL STPD/dL |
| `resolution_ml_dl` | 呼叫端預先指定的最小可辨含量差，0.000001 至 50 mL STPD/dL |

以上界限只限制計算。拒絕缺值、非有限數與不符規格的單位數值。API 無法識別填入數值時的單位誤用。以十進位運算後轉浮點數，不做臨床取整。

## 什麼情況不能反推分流？

```mermaid
flowchart TD
    A["檢查同步聲明與範圍"] --> B{"Cv ≤ Ca ≤ Cc"}
    B -->|否| C["incompatible_contents"]
    B -->|是| D{"Cc − Cv 大於辨識界限"}
    D -->|否| E["unresolved_gradient"]
    D -->|是| F["反推有效分流比例"]
    E --> G["反解留空，保留正向核算"]
    C --> G
```

- 預測出口含量是 $(1-s)C_c+sC_v$。MCP `calculate` 的 `result` 和 REST `result.value` 均為此值。`residual_ml_dl` 是 Ca 減該值。
- `inferred_shunt_fraction` 為 $(C_c-C_a)/(C_c-C_v)$，不可識別時為 `null`。反推的有效靜脈摻混無法分辨解剖分流、通氣灌流異質性或肺水腫。解析度門檻也不能保證估值精確。
- `delivery_ml_min` 使用 $10 Q C_a$，`predicted_delivery_ml_min` 改用預測值。`extraction_fraction` 為 $(C_a-C_v)/C_a$，Ca 低於 Cv 時留空。流量未平衡或全身儲氧改變時不可據此推斷組織耗氧。
- 使用同一模擬器產生的各欄只能查核算術。醫學適用性與臨床效能尚待驗證。

## 三個合成輸入窗的實際回讀

<!-- demo -->

在本庫根目錄使用[範例資料](../examples/pulmonary-oxygen-mix.json)，本機 pre-commit 入口逐筆核對 MCP 與共用領域計算器。欄序依次為預測氧含量、氧輸送量、反解狀態與分流比例。

```sh
git hook run --to-stdin=examples/pulmonary-oxygen-mix.json pre-commit -- --oxygen-mix-stdin 2>&1 |
  jq -r '.windows[] | [.predicted_arterial_ml_dl,.delivery_ml_min,.inverse_status,.inferred_shunt_fraction] | @tsv'
```

![三次合成氧含量核對與受限的分流反解](../docs_site/assets/screenshots/pulmonary-oxygen-mix.png)

第二窗血流減半，氧含量相同，氧輸送減半。第三窗含量差等於辨識界限，最後一欄留空。
