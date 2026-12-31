> 開發依 AGENTS.md，直接改寫並同步呼叫端。只跑本機 pre-commit 必要選測，停用 CI、全量測試與 pre-push。

# MedicalCalc MCP 的計算責任

本庫維護指定版本的既有量表、醫學公式和評分解讀。使用者要執行已收錄計算時，由註冊表選定工具，驗證輸入、量綱、族群與時間窗後回傳結果。缺少必要值時列出缺口，禁止猜值。保留工具 ID、服務版本、來源、捨入與限制，交由呼叫端解讀。

例如同一名稱的量表有更新版本，先核對公式和分界點。若定義改變，需增加可區分的版本、測例與相容策略。新推導的研究公式需先完成來源、適用性和獨立驗算審查才能納入。量表風險值不能直接當成個案因果結論。

## 架構與流程

**計算與審查分工**

```mermaid
flowchart LR
    N1["工具識別碼"] --> N2["領域層公式"] --> N3["計分結果"]
    N4["版本與輸入單位"] --> N2
    N3 --> N5["宿主審閱"]
```

**如何核對量表**

```mermaid
flowchart LR
    N1["取得原始定義"] --> N2["查適用條件"] --> N3["測試閾值兩側"] --> N4["比較取整規則"] --> N5["保留出處"]
```

### 操作畫面

兩組合成心率及收縮壓直接呼叫領域層計算器，結果為比值。

![兩組合成心率及收縮壓直接呼叫領域層計算器，結果為比值](../docs_site/assets/screenshots/shock-index.png)

## 從實數定理到計分實作

以 [ShockIndexCalculator](../src/domain/services/calculators/shock_index.py#L172) 為例，令 h 為每分鐘心跳數、p 為收縮壓（mmHg）。有限且通過範圍檢查時 p > 0。可直接查 Mathlib 的 [div_lt_iff₀](https://github.com/leanprover-community/mathlib4/blob/8f9d9cff6bd728b17a24e163c9402775d9e6a365/Mathlib/Algebra/Order/GroupWithZero/Unbundled/Basic.lean#L1134) 和 [div_lt_div_of_pos_right](https://github.com/leanprover-community/mathlib4/blob/8f9d9cff6bd728b17a24e163c9402775d9e6a365/Mathlib/Algebra/Order/GroupWithZero/Unbundled/Basic.lean#L1192)。實數下 h/p < t 等價於 h < t·p，固定 p 時比值隨 h 嚴格遞增。

程式先以浮點數計算，再以 `round(h / p, 2)` 分類。成人合成輸入中，200/201 嚴格小於 1，計分與 100/100 同為 1.00。199/200 的 Python 結果為 0.99。直接用未捨入比值判斷閾值會改變分支。調整順序前應核對原量表版本，針對實際輸出與解讀分別保留邊界案例。

以上為固定版本的定理對照。本庫未用 Lean 驗證 Python 浮點語義、閾值的臨床有效性或完整計分流程。

## 不規則節律的量測算術

[兩個心輸出工具](cardiac-output-window.md)接收同截面的配對時間與體積，或獨立流量波形。不得由 ECG、A-line 或指端波形猜出每搏量。缺少校準、時鐘或連續資料要先處理。

## 相依與驗收

使用 Python 3.12 以上，執行 `uv sync --locked --extra dev --group dev`。採用 MCPServer 2.3.0，HTTP 與 SSE 由 Uvicorn 設定網路與 TLS。Starlette 1.10.0、Pydantic 2.14.4、pytest 9.2.0、mypy 2.4.1 及 Ruff 0.17.7 與推導環境同版。


## Agent 交接契約

[agent-contract.json](../agent-contract.json) 列出本庫能提供的成果、支援的主張、選用輸入與停止條件。五個專案獨立安裝，沒有跨庫執行時依賴。選用輸入是可攜式成果，允許雙向審查，禁止自動遞迴呼叫。契約描述宿主包裝的交接格式，原生工具輸出仍由各自的介面定義。

宿主 Agent 負責拆解問題、選工具、核對假設及判斷是否需要補資料。工具只接受明確輸入，回傳可重播的結果或失敗原因。宿主保留原始目標、使用的命令與結果，將缺漏交給模型判斷。缺少前提或結果互相矛盾時要停止推論。不得用數學或數值測試替代臨床驗證。

交接必填 kind、source_commit（完整 Git SHA）、input_sha256（已授權去識別輸入的摘要）、limitations（限制清單）、payload（依 provides.required_fields）。不傳病歷原文或病人識別資訊。定理未驗、量表超出適用範圍或資料可能重複使用時，保留未決狀態。

## 先判斷要回答的問題

| 問題 | 維護者 | 可以採用的產物 |
| --- | --- | --- |
| 病例有哪些證據、反證和替代解釋？ | RootCause MCP | 來源、時間軸、鑑別診斷、因果審查與人工覆核狀態 |
| 已發表的指定版本量表如何計分？ | MedicalCalc MCP | 計算器 ID、輸入單位、分數、限制與出處 |
| 給定方程與假設，結論是否唯一？ | NSForge | 可重播的式子、量綱檢查、界限或反例 |
| 指定假設下的數學命題有沒有證明？ | Lean 形式驗證專案 | 具名定理、完整前提、版本及檢查結果 |
| 參數可否從含噪觀測還原？耦合後如何演化？ | 生理模擬專案 | 固定協定下的軌跡、誤差及可重現性紀錄 |

只需要一種產物時，直接使用該專案。由宿主 Agent 按需選擇入口，各專案可獨立安裝、測試和發版。勿在套件中匯入相鄰 checkout、共用虛擬環境或讀取對方資料庫。跨專案引用時，保留產物版本或 commit、輸入定義與單位、適用前提、結果、限制及可重驗的位置。缺少來源或工具時標為未驗證。這是交接清單，無須新增服務或修改既有 API。

公開範例只使用合成或可授權公開的資料。跨程序只傳必要且已獲授權的欄位，禁止轉送病歷原文、識別碼或憑證。

## 研究算術與來源分類

[合成腎臟時窗](renal-window.md) 使用已知的濾液、排泄與補液累積量，核對雙庫血量變化。尿袋讀值不能提供濾出量。

[全血三相分配](blood-partition.md) 只在本機檢查合成假設的數值，尚未收入臨床註冊表。相同總濃度可對應多種游離濃度，呼叫端必須給定結合參數。

[公式來源清單](../data/formula_provenance.json) 將六項既有計算列為 `derived`。其中 `hydraulic_power_window` 做有向時間積分，`pulmonary_oxygen_mix` 與 `regional_oxygen_mix` 依指定流量或容積混合，`regional_fick_oxygen` 用區域收支，`timed_urine_output` 僅換算收集量，`weir_calorimetry` 省略尿氮修正。這些分類描述運算與原始來源的關係。審查狀態及適用限制仍按個別計算器記錄。
