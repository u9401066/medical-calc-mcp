# 兩條病程的平均壓差與平均流量相同，做功也相同嗎？

<!-- key-document -->

`hydraulic_power_window`（`hydraulic-power-v1`）核算指定截面的有號水力功率。當高壓差與大流量同時出現時，乘積的平均可以大於平均值的乘積。若兩者錯開，差值也可能為負。只有兩個平均值時無法還原這個差值。

## 呼叫端必須先確認哪些資料？

```mermaid
flowchart LR
  A["壓力時鐘與已扣回壓的壓差"] --> C{"同一截面與時鐘"}
  B["流量時鐘與有號流量"] --> C
  C -->|否| D["停止，重新確認量測"]
  C -->|是| E["配對各段壓差與流量"]
```

| 欄位 | 約定 |
| --- | --- |
| `pressure_edges_s`、`flow_edges_s` | 兩個秒數陣列，各含 N + 1 個邊界，同一原點且逐一相等，嚴格遞增 |
| `delta_pressure_mmhg` | N 個已扣除參考回壓的壓差，mmHg。方向與流量一致 |
| `flow_l_min` | N 個同截面容積流量，L/min，逆流為負 |
| `basis` | 固定為 `synchronized_same_site_piecewise_constant`。確認同截面、已同步、每段壓差及流量各自恆定 |

取連續左閉右開時間窗，N 為 1 到 4096 的工程限制。每段必須有兩個量，拒收缺值、布林值、數字字串、非有限數、時鐘錯位、零長度或未確認的量測。數值零有效。勿以零補缺漏。介面只能檢查宣告與數值，不會從時間戳推斷探頭共址、儀器同步或校準品質。兩個不同步的感測器即使輸入相同時間戳仍不適用。

## 如何得到 W 和 J？

```mermaid
flowchart TD
  A["每段壓差、流量及秒數"] --> B["逐段乘積乘以秒數和換算係數"]
  B --> C["累加能量 J"]
  C --> D["除以總秒數得到平均功率 W"]
  A --> E["兩個時間加權平均值相乘再換算 W"]
  D --> F["兩種算法相減得到共變差 W"]
  E --> F
```

令每段長度為 $d_i$，總長 $T=\sum_i d_i$。對任意量 $z$，以 $E(z)=\sum_i z_i d_i/T$ 計時間加權平均。採用約定毫米汞柱，$1\text{ mmHg}=13595.1\times9.80665\times0.001\text{ Pa}=133.322387415\text{ Pa}$。每 L/min 為 $1/60000$ m³/s。令 $k=133.322387415/60000$。

| 回讀欄位 | 算術定義 |
| --- | --- |
| `mean_power_w` | $kE(\Delta P Q)$，MCP 的 `result` 及 REST 的 `result.value` |
| `product_of_means_w` | $kE(\Delta P)E(Q)$ |
| `covariance_w` | 上列第一項減第二項，保留符號 |
| `energy_j` | $k\sum_i \Delta P_i Q_i d_i$ |

使用解析後數值的十進位表示做有理數運算，最後才轉為浮點數，不作臨床取整。輸出超出有限浮點正常範圍時拒收。段內若仍有脈動，分別計算的段均值無法重建瞬時乘積。不可從此處的功率推定心室做功、臨床 CPO 分數、組織灌流或治療效益。

## 四個合成窗的實際回讀

<!-- demo -->

[輸入](../examples/hydraulic-power.json)每窗兩段各 6 秒，平均壓差均為 80 mmHg，平均流量均為 5 L/min。命令先呼叫本機已註冊的 MCP `calculate`，並核對同一計算器的領域層結果。兩個入口共用實作。下表式輸出的三欄依序是平均功率、均值乘積、共變差，單位均為 W。

```sh
git hook run --to-stdin=examples/hydraulic-power.json \
  pre-commit -- --hydraulic-power-stdin 2>&1 |
  jq -r '.windows[] | [.mean_power_w,.product_of_means_w,.covariance_w] | @tsv'
```

![四個合成窗在本機 MCP 和領域層回讀的一致結果](../docs_site/assets/screenshots/hydraulic-power.png)

第一、四窗各有一個固定量，共變差為零。第二、三窗只交換流量的先後次序，共變差從正轉負。此回讀器只接受 1 至 24 個合成窗組成的陣列，總長上限 8192 bytes。領域層、MCP 及 REST 具名選測為 `git hook run pre-commit -- --hydraulic-power`。

## 依據與限制

[Yttervoll 等人，Physiological Reports 2026，第 14 卷 e70795，表 1](https://pmc.ncbi.nlm.nih.gov/articles/PMC13097327/#phy270795-tbl-0001) 定義同步壓流乘積的平均、穩態乘積及差值。此工具沿用時間積分方法，以呼叫端提供的有號壓差及分段常值模型核算壓力功，不重現該研究的受試者採樣方式，也沒有該研究的臨床驗證。工具狀態為 `needs_review`。
