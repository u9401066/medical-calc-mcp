# 不規則節律下，如何算同一段時間的心輸出？

<!-- key-document -->
<!-- demo -->

兩個工具都只做量測算術。提供連續的時段體積或有向流量，才有心輸出。輸入可以來自同一截面的校準量測，也可以來自明示的模擬。單看 ECG 的 RR、動脈壓、血流速度或指端光波都不足以確定流量。

**手上的資料支援哪一個工具？**

```mermaid
flowchart LR
  Q["同一截面、連續時間"] --> V["時段體積 mL"] --> W["cardiac_output_window"]
  Q --> F["校準流量 mL/s"] --> T["cardiac_output_trace"]
  W --> R["時間平均 L/min"]
  T --> R
  G["只有 RR、壓力或指端波形"] --> H["缺少獨立流量資料，停止"]
```

## 前向與淨流量

固定測量平面與正向，時間以秒計。設 $Q(t)$ 為 mL/s，$T=b-a>0$。淨輸出為

$$
\overline{CO}_{net}=\frac{0.06}{T}\int_a^b Q(t)\,dt
=\frac{0.06}{T}\sum_i V_i.
$$

前向體積積分 $\max(Q,0)$，逆流量的絕對體積積分 $\max(-Q,0)$。淨值為兩者之差。若 $N$ 段都是完整 R 到 R，窗內心率 $60N/T$ 乘上同窗每搏平均體積 $\sum_i V_i/N$ 再除以 1000，**即使 RR 不等也成立**。跨界射血只算落在該時間窗的部分。量測窗內的體積與按觸發事件分配的完整每搏量可能不同。

兩段各 0.5、1 秒，對應 30、90 mL，則 $T=1.5$ 秒、120 mL、80 次／分、60 mL／搏，得到 **4.8 L/min**。先平均 120 與 60 次／分再乘 60 mL 會得 5.4。把各搏 3.6 與 5.4 L/min 等權平均得到 4.5。兩者都讓短時段權重過高。

**有反向流動或觀測窗切到一半時，如何保留正確的面積？**

```mermaid
flowchart TD
  A["時間嚴格遞增且涵蓋整窗"] --> P{"截窗邊界可區分？"}
  P -->|是| B["在起點和終點線性插值"]
  P -->|否| X["回報精度不足，停止"]
  B --> C{"線段跨越零流量嗎"}
  C -->|是| D["在零點分成兩個三角形"]
  C -->|否| E["積分同號梯形"]
  D --> V{"各方向面積可表示？"}
  E --> V
  V -->|否| X
  V -->|是| F["分別加總前向與逆流體積"]
  F --> G["依 volume_kind 取淨量或前向量"]
  G --> I["先除以窗長再乘 0.06"]
```

## 操作畫面

使用 `git hook run pre-commit -- --cardiac-window-readback` 在本機透過 MCP `calculate` 重播下列合成案例。第二例從每秒 +100 mL 線性降至 −100 mL，過零點在 0.5 秒，正、反向各 25 mL。先把端點的負流量改成零會把前向面積誤算為 50 mL。

![本機 MCP 計算兩搏與過零血流的實際結果](../docs_site/assets/screenshots/cardiac-window.png)

用 `get_tool_schema` 取得欄位後呼叫 `calculate`。以下陣列也可當成 `git hook run --to-stdin=calls.json pre-commit -- --cardiac-window-stdin` 的輸入。REST 路徑為 `/api/v1/calculate/{tool_id}`，請求主體只保留 `params` 物件及其外層鍵。

```json
[
  {"tool_id":"cardiac_output_window","params":{"interval_seconds":[0.5,1],"volume_ml":[30,90],"interval_kind":"complete_rr","volume_kind":"net"}},
  {"tool_id":"cardiac_output_trace","params":{"time_seconds":[0,1],"flow_ml_per_second":[100,-100],"start_seconds":0,"end_seconds":1,"volume_kind":"forward"}}
]
```

| 輸入 | 契約與拒收條件 |
| --- | --- |
| `interval_seconds`、`volume_ml` | 1–4096 組等長有限數列，每段時間嚴格為正。依序提供連續區間實測積分，保留真正的零值。 |
| `interval_kind` | `complete_rr` 要有完整逐搏界線。`time_bins` 可含邊界切段，僅回傳時間與體積摘要。 |
| `time_seconds`、`flow_ml_per_second` | 2–4096 個有限值，時間嚴格遞增。`start_seconds` 小於 `end_seconds`，不得外插。若資料斷訊，先分窗處理。 |
| `volume_kind` | `net` 允許帶符號的體積。`forward` 的已積分體積不可為負，原始流量仍保留負值以計算過零點。 |

兩個 schema 要求精確欄名和單位。缺值、布林、數字字串與未宣告欄位會被拒收。4096 是傳輸上限。結果使用浮點數和 `math.fsum`，過程及回傳無十進位捨入，截圖只將流率顯示至兩位。兩工具的 `component_scores` 都列出所選體積定義和時間。模擬交接只傳合成數字，依 [agent 契約](../agent-contract.json) 另存來源、單位與限制。

## 浮點精度邊界

兩個工具保留實測零值與正反流量剛好相消的淨零。輸入整數若轉成雙精度後改變數值，或輸入、時間差、積分體積及流率超出有限正規浮點範圍，計算會回報錯誤。非零量小到只剩次正規數或已知會下溢成零，也會停止。這些限制來自數值表示，沒有設定最短臨床時間窗。

`cardiac_output_trace` 另會檢查兩個截窗端點在樣本內的相對位置。若相對位置重合或內點被捨到邊界，無法可信地插值。線段只要曾經為正或為負，對應方向應有正面積。若其中一側消失，即使另一側仍可計算也會拒收。請先核對原始時間與單位，盡量在轉換為浮點數之前扣除共同時間原點。系統無法察覺上游已捨成零的資料。

## 適用與證據

此為推導算術 1.0.0，適用於具備上述資料的時間窗，沒有族群常模或診斷閾值。時間排序不能驗明感測器是否漏測、斷線或換位置。分段線性插值會遺失取樣間的快速變化。輸出無法單獨辨識心律原因、器官灌流或血氧。

- [King 與 Lowery，2023](https://pubmed.ncbi.nlm.nih.gov/29262215/) 說明 CO 的生理定義。[Clark 等，1997](https://pubmed.ncbi.nlm.nih.gov/9316536/) 在 16 位接受房室結消融的 AF 病人中比較相同平均心室率下的不同節律。這項研究不提供通用的 AF 折減係數。
- [NSForge](https://github.com/u9401066/nsforge-mcp/commit/1c918f1553564485d5ef98c2e41bb25f3f4ac761) 提供可重播的算術推演。[Bridge 的積分分割與窗界證明](https://github.com/u9401066/nsforge-lean4-bridge/blob/661c1be15f6e16ded5ab007b5c0854ad58383a81/lean/CardiacOutput.lean#L302-L405) 適用其明示的數學前提。Python 浮點程式、量測可信度與臨床效果另行驗證。
- [ClinicalRuleBench](https://github.com/u9401066/clinicalrulebench) 負責上游逐搏模擬。將其每個 `rrSeconds` 配對同一段的 `netMl`，不要代入決定充盈的前一個 RR。MedicalCalc 的數值重算不依賴模擬引擎。
