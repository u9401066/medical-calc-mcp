# 肺內血流混合如何影響動脈氧含量和氧輸送？

<!-- key-document -->

`pulmonary_oxygen_mix`（`pulmonary-oxygen-mix-v1`）適用於成人研究中同一時點、同一氧含量定義的兩股血流。呼叫端須確認混合點沒有儲存、額外來源或再循環。使用動態模擬時，取混合處立即出口。不可用經過運輸和儲存的其他動脈池或延遲的指尖 SpO₂ 代替。

## 混合血流與獨立比對值來自哪裡？

```mermaid
flowchart TD
    A["交換末端血 Cc"] --> M["依血流比例混合"]
    B["混合靜脈血 Cv"] --> M
    S["假設分流比例 s"] --> M
    M --> Q["多區依各床完整血量加權"]
    Q --> V["實際旁路比例與有效分流分列"]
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
    A["同步取樣，指定 Cc 或理想參照"] --> B{"Cv ≤ Ca ≤ Cc"}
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

## R22　相同動脈氧含量可能代表不同旁路血量嗎？

`regional_oxygen_mix`（`regional-oxygen-mix-v1`）將同一質量平衡用於 1 至 32 個平行區域。這是成人研究算術核對，尚未驗證能否預測個人病程。`basis` 必須是 `synchronized_regional_volumes`，確認共同時間窗、共同混合靜脈入口、相同單位和直接出口。保持三個陣列等長且順序一致。

- `seconds` 為同窗 0.001 至 86400 秒。`bed_ml` 是各區實際通過量 $V_i$（每區 0 至 12000 mL，總量須正），已含旁路。`bypass_fraction` 是各區旁路比例 $s_i$（0 至 1）。
- `capillary_ml_dl` 是各交換流末端 $C_i$，`venous_ml_dl` 是共同入口 $C_v$。兩者皆 0 至 50 mL STPD/dL。若交換通過量為零可將末端設 `null`。無血流的區域出口留空。若某區全數旁路，出口為 $C_v$。
- `ideal_capillary_ml_dl` 是明確提供的理想參照 $C_*$（0.000001 至 50 mL STPD/dL）。`resolution_ml_dl` 沿用前節範圍。沒有理想值時可在合成實驗中指定最高交換區含量作為比較基準，須另記來源與限制。不能將此基準當作實測理想肺。
- 取同窗各實際流路的血量加權含量。若入口或旁路比例隨時間改變，應先逐段計算，保留各段分子和通過量。單一末端快照只代表該次跨床步長。

令 $V=\sum_i V_i$，每區完整出口為 $M_i=(1-s_i)C_i+s_iC_v$。最後出口 $C_a=\sum_i V_i M_i/V$。每區只扣一次旁路。`oxygen_uptake_ml` 是 $V(C_a-C_v)/100$ 的有號氧氣體積。`delivery_ml_min` 用 $10QC_a$，$Q=60V/(1000\,t)$ L/min，是此出口的通量。經過肺靜脈與左心儲留後，系統送氧可能不同。

`actual_bypass_fraction` 為 $\sum_i V_i s_i/V$，只描述輸入流路。`effective_shunt_fraction` 使用 $(C_*-C_a)/(C_*-C_v)$，不符合前節反解條件時回 `null`。低通氣灌流比與擴散受限都可能影響有效分流。

### 三個區域對照的實際回讀

<!-- demo -->

[合成輸入](../examples/regional-oxygen-mix.json)固定兩床通過量 75 和 25 mL、共同入口 12、理想參照 20。下列指令同時核對本機 MCP 與領域計算器。欄序為出口含量、實際旁路比例、有效分流比例、該窗攝氧 mL。

```sh
git hook run --to-stdin=examples/regional-oxygen-mix.json pre-commit -- --regional-oxygen-stdin 2>&1 |
  jq -r '.windows[]|[.predicted_arterial_ml_dl,.actual_bypass_fraction,.effective_shunt_fraction,.oxygen_uptake_ml]|@tsv'
```

![同一出口可有兩組實際旁路，第三窗同時存在交換受限與旁路](../docs_site/assets/screenshots/regional-oxygen-mix.png)

前兩組的出口都是 19，第一組第二床交換末端只有 16 且無旁路，第二組該床末端達 20 但有一半旁路。第三組同時施加兩項限制，理想參照下的有效分流達 18.75%，實際旁路仍是 12.5%。
