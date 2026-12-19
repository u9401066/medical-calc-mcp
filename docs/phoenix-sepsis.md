# Phoenix 兒科敗血症判準與 Phoenix-8

`phoenix_sepsis` 回答一個具體問題。**兒童有疑似或確認感染時，這次就醫首日的觀測是否達到 2024 年 Phoenix 判準？** 四器官總分至少 2 分符合敗血症判準，其中至少 1 分來自心血管系統才也符合敗血性休克判準。Phoenix-8 額外描述四個器官系統，沒有獨立的敗血症切點。數字 8 指器官系統數。

工具狀態為 `needs_review`。未測量項目依共識加零分，因此低分無法排除疾病。這個工具不適合早期篩檢、個人死亡預測、延後評估或自動選擇治療。`pediatric_sofa` 是 [2017 年 pSOFA](https://pmc.ncbi.nlm.nih.gov/articles/PMC6583375/) 的另一個六器官工具。單次 pSOFA 無法判定感染或相對於基準的變化。

**哪些器官可以改變敗血症判準？**

```mermaid
flowchart LR
    A["呼吸 0–3、心血管 0–6"] --> C["Phoenix 0–13"]
    B["凝血 0–2、神經 0–2"] --> C
    C --> D["搭配疑似感染評估判準"]
    C --> E["Phoenix-8 0–17"]
    F["延伸四系統各 0–1"] --> E
```

**哪些情況應該停止或只回傳分數？**

```mermaid
flowchart TD
    A{"年齡與住院條件符合？"} -->|否或不明| B["停止，補齊或核對資料"]
    A -->|是| C{"時間、單位與核心觀測有效？"}
    C -->|否| B
    C -->|是| D["按時點算各器官，再取各自最高值"]
    D --> E{"明確指定疑似感染？"}
    E -->|未填| B
    E -->|false| F["兩項判準均為 null"]
    E -->|true| G["用四器官總分及心血管分判讀"]
    G --> H["一併檢視未測項目與觀測截止時間"]
```

## 輸入及資料邊界

MCP 可先用 `discover` 搜尋 `Phoenix-8`，以 `get_tool_schema` 查 `phoenix_sepsis`，再用 `calculate` 傳 `tool_id` 與 `params`。REST 接受 `POST /api/v1/calculate/phoenix_sepsis`，請求內容為 `{"params": …}`。`calculate_batch` 只給摘要，需檢查缺值與分項時請用單次計算。兩種介面共用[領域實作](../src/domain/services/calculators/phoenix_sepsis.py)。[PR #3](https://github.com/u9401066/medical-calc-mcp/pull/3) 的草稿參數與獨立 MCP 函式已由本契約取代。無須安裝外部評分套件。

五個頂層欄位全部必填。

| 欄位 | 規則 |
|---|---|
| `age_months` | 本次就醫起點的實足月齡，0 ≤ 月齡 < 216，可用小數。早產不校正月齡。 |
| `birth_hospitalization` | 出生後的原次住院不適用，僅接受 `false`。 |
| `postconceptional_age_at_least_37_weeks` | 需確認就醫時受孕後年齡至少 37 週，僅接受 `true`。出生時的妊娠週數本身不足以判定。 |
| `suspected_infection` | 已有疑似或確認感染填 `true`。明確無此情境填 `false`，只計算分數。不明時應先查證。 |
| `observations` | 同一次就醫 1–1,441 筆觀測。每筆 `hour` 為自就醫起經過的小時數，可用小數，範圍 0–24，嚴格遞增且不可重複。1,441 是介面上限。 |

每筆觀測需要至少一項實際資訊，整次至少一項可評分的核心觀測。未測欄位請省略，不用 `null`、字串、預設正常值或零替代。數字必須有限，布林與整數分開驗證。未宣告欄名、混用單位欄名、缺少配對資料或沒有可用核心觀測會拒算。工具無法從數值本身識別錯填單位。

**時間對齊由呼叫端負責。** 每筆先算同一時點的器官分數，首日各器官分別取最高分後加總，同分記最早時點。兩筆分開記載的心血管或凝血異常不會在器官內自動相加。這裡沒有重建原始病歷、向前延用舊測值或推斷持續輸注。請先依[作者 EHR 說明](https://cu-dbmi-peds.github.io/phoenix/articles/ehr_implementation_notes.html)和原始量測時間確認哪些數值在各時點仍適用。錯失同時存在的觀測可能低估分數。首日尚未結束時，只能描述到目前為止的資料。

## 逐項核對

| 系統 | 輸入及閾值 |
|---|---|
| 呼吸 | 同時提供 `respiratory_support`、`fio2_fraction` 0.21–1 與 `pao2_mmhg`（非負）或 `spo2_percent`（整數 0–100）。同一時點有動脈 PaO₂ 時優先算 P/F。僅在 SpO₂ ≤97% 時可算 S/F。無支持 `none` 只接受 FiO₂ 0.21，得 0。氧氣 `supplemental_oxygen`、高流量 `high_flow`、非侵襲 `non_invasive` 或侵襲支持 `invasive_mv` 時，P/F <400 或 S/F <292 得 1。僅 `invasive_mv` 下，P/F <200 或 S/F <220 得 2，P/F <100 或 S/F <148 得 3。兩種比值只用其中一種。 |
| 心血管 | 同時使用的 `vasoactives` 種數、`lactate_mmol_l`（0–50）和 `map_mmhg`（1–300）各 0–2 分。藥品 0、1、至少 2 種依序為 0、1、2 分。動脈或靜脈乳酸 ≥5 得 1，≥11 得 2。MAP 依下表。 |
| 凝血 | `platelets_billion_l` <100（10⁹/L）、`inr` >1.3、`d_dimer_mg_l_feu` >2（mg/L FEU，範圍 0–500）、`fibrinogen_mg_dl` <100，各 1 分，上限 2 分。不可直接代入 DDU。 |
| 神經 | 總 `gcs` 整數 3–15，≤10 得 1。`bilaterally_fixed_pupils` 只有雙側瞳孔固定才填 `true`，得 2。兩者合計上限 2，解讀時須考量鎮靜與其他干擾。 |
| 內分泌 | `glucose_mg_dl`（5–2,000）<50 或 >150 得 1。 |
| 免疫 | `anc_per_ul` <500 或 `alc_per_ul` <1,000 得 1，使用每微升細胞數。作者套件的單位是千個細胞每微升，對照時須除以 1,000。 |
| 腎 | `creatinine_mg_dl`（0–50）達下表門檻得 1。 |
| 肝 | `total_bilirubin_mg_dl`（0–100）≥4 或 `alt_iu_l` >102 得 1。 |

其餘檢驗數值均須非負。`vasoactives` 只列實際持續且全身性輸注的不同成分，接受 `epinephrine`、`norepinephrine`、`dopamine`、`dobutamine`、`milrinone` 和用於休克的 `vasopressin`。已確認沒有可計入的藥品時填 `[]`。局部用藥、單次推注或其他用途的 vasopressin 不計。MAP 優先用實測動脈壓，缺少實測值時才由呼叫者估算 (SBP + 2 × DBP) / 3。

| 實足月齡 | MAP 得 2 分（mmHg） | MAP 得 1 分（mmHg） | 肌酐得 1 分（mg/dL） |
|---|---|---|---|
| [0, 1) | <17 | [17, 31) | ≥0.8 |
| [1, 12) | <25 | [25, 39) | ≥0.3 |
| [12, 24) | <31 | [31, 44) | ≥0.4 |
| [24, 60) | <32 | [32, 45) | ≥0.6 |
| [60, 144) | <36 | [36, 49) | ≥0.7 |
| [144, 216) | <38 | [38, 52) | ≥1.0 |

月齡與分數以輸入值直接比較，氧合比值以十進位表示交叉相乘，計分前不捨入。共識表的整數區間在端點容易混淆，這裡採作者 1.1.3 軟體的嚴格小於。例如侵襲通氣時，P/F 恰為 200 或 S/F 恰為 220 都得 1 分。未滿 1 個月時 MAP 30.5 仍得 1 分。滿 216 個月依共識排除，即使底層參考函式能計算這個端點。

## 合成案例與輸出

<!-- demo -->

在專案根目錄執行 `git hook run pre-commit -- --phoenix-readback`。這是[本機 MCP 用戶端](../scripts/phoenix_readback.py)實際呼叫計算器的輸出。下方是第二次呼叫所用的 `params`。

```json
{
  "age_months": 36,
  "birth_hospitalization": false,
  "postconceptional_age_at_least_37_weeks": true,
  "suspected_infection": true,
  "observations": [
    {"hour": 1, "gcs": 11, "glucose_mg_dl": 49, "anc_per_ul": 499, "creatinine_mg_dl": 0.6, "total_bilirubin_mg_dl": 4},
    {"hour": 2, "spo2_percent": 90, "fio2_fraction": 0.36, "respiratory_support": "non_invasive", "lactate_mmol_l": 5}
  ]
}
```

![實際 MCP 回讀，首小時 Phoenix 為 0、延伸分數為 4，加入低氧與乳酸後變成 2 與 6，並顯示不評估和拒算兩種情境](../docs_site/assets/screenshots/phoenix-sepsis.png)

第一小時，四個延伸器官各得 1 分，核心只有 GCS 11 可用，因此核心為 0。第二小時，非侵襲通氣的 S/F 為 90 / 0.36 = 250，呼吸加 1 分，乳酸 5 再加 1 分，符合疑似感染情境下的兩項判準。後兩列分別更改感染情境及住院別，示範如何保留算術或拒絕計算。

MCP 的 `result` 與 REST 的 `result.value` 都是四器官分數。MCP 的 `component_scores` 和 REST 的 `result.component_scores` 提供同一份明細。

- `total_score`、`phoenix8_score`、`organ_scores` 和 `peak_hour` 可追溯各器官何時達到最高分。完全未測的器官在總分中為 0，時點為 `null`。
- `missing_organs`、`unmeasured_fields`、`through_hour`、`respiratory_basis`、`excluded_spo2_over_97` 和 `limitations` 是解讀分數前應讀的資訊。首日曾量過某項，不代表每一筆都有量。
- `sepsis_criteria_met` 和 `septic_shock_criteria_met` 的 `false` 只表示現有觀測未達判準，`null` 表示感染前提不成立、未評估。交接時按 [agent 契約](../agent-contract.json) 保存來源版本、單位、無捨入及缺值限制，勿轉成似然比。

## 來源與驗證界限

1. [Schlapbach 等，JAMA 2024，表與註腳](https://pmc.ncbi.nlm.nih.gov/articles/PMC10900966/) 定義適用範圍、四器官計分和感染條件，PMID 38245889。
2. [Sanchez-Pinto 等，JAMA 2024](https://pmc.ncbi.nlm.nih.gov/articles/PMC10900964/) 說明首 24 小時各器官最差分數和模型開發，PMID 38245897。文章記載 2024 年 3 月 6 日更正補充資料 eFigure 9。八器官細節另核對作者發布的程式。
3. [DeWitt 等，JAMIA Open 2024](https://doi.org/10.1093/jamiaopen/ooae066)，PMID 38966078。[作者更新紀錄](https://cu-dbmi-peds.github.io/phoenix/news/index.html) 記載 1.1.2 修正免疫門檻，本次比對採 [R 1.1.3](https://cran.r-project.org/package=phoenix) 的函式內容和 [Python 1.1.3](https://pypi.org/project/phoenix-sepsis/1.1.3/) 的 `phoenix8` 輸出。

[本機選測](../tests/test_phoenix_sepsis.py) 涵蓋臨界值、單位、缺測、排除、同時點優先序、跨時點合併限制，以及 MCP 和 REST 一致性。另以自建的 104 筆合成單時點資料逐項比對作者 Python 套件。假定皆有疑似感染，先換算 ANC、ALC 及氧合比值。8 個器官、2 個總分、2 個判準共 1,248 個輸出均相同。

| 合成資料組 | 筆數 | 設計 |
|---|---:|---|
| 年齡 | 48 | 六個月齡帶下界，各取 MAP 兩個切點及各自低 0.5，交叉肌酐門檻及低 0.01。 |
| 呼吸 | 24 | FiO₂ 0.25，PaO₂ 100、99、50、49、25、24 或 SpO₂ 73、72、55、54、37、36，交叉非侵襲與侵襲支持。 |
| 其餘欄位 | 31 | 36 個月，單獨變動乳酸、GCS、瞳孔、凝血四項、血糖、ANC、ALC、膽紅素、ALT 與藥品數。 |
| 上限 | 1 | 同時有八器官異常，確認總分上限 13 與 17。 |

此比對只涵蓋指定合成資料的算術。沒有使用病人資料，也未驗證本地病歷抽取、感染判定、跨時點資料完整性或臨床效益。
