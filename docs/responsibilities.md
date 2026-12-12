# MedicalCalc MCP 的計算責任

本庫維護指定版本的既有量表、醫學公式和評分解讀。使用者要執行已收錄計算時，由註冊表選定工具，驗證輸入、量綱、族群與時間窗後回傳結果。缺少必要值時列出缺口，禁止猜值。保留工具 ID、服務版本、來源、捨入與限制，交由呼叫端解讀。

例如同一名稱的量表有更新版本，先核對公式和分界點。若定義改變，需增加可區分的版本、測例與相容策略。新推導的研究公式需先完成來源、適用性和獨立驗算審查才能納入。量表風險值不能直接當成個案因果結論。

## 從實數定理到計分實作

以 [ShockIndexCalculator](../src/domain/services/calculators/shock_index.py#L172) 為例，令 h 為每分鐘心跳數、p 為收縮壓（mmHg）。有限且通過範圍檢查時 p > 0。可直接查 Mathlib 的 [div_lt_iff₀](https://github.com/leanprover-community/mathlib4/blob/8f9d9cff6bd728b17a24e163c9402775d9e6a365/Mathlib/Algebra/Order/GroupWithZero/Unbundled/Basic.lean#L1134) 和 [div_lt_div_of_pos_right](https://github.com/leanprover-community/mathlib4/blob/8f9d9cff6bd728b17a24e163c9402775d9e6a365/Mathlib/Algebra/Order/GroupWithZero/Unbundled/Basic.lean#L1192)。實數下 h/p < t 等價於 h < t·p，固定 p 時比值隨 h 嚴格遞增。

程式先以浮點數計算，再以 `round(h / p, 2)` 分類。成人合成輸入中，200/201 嚴格小於 1，計分與 100/100 同為 1.00。199/200 的 Python 結果為 0.99。直接用未捨入比值判斷閾值會改變分支。調整順序前應核對原量表版本，針對實際輸出與解讀分別保留邊界案例。

以上為固定版本的定理對照。本庫未用 Lean 驗證 Python 浮點語義、閾值的臨床有效性或完整計分流程。

## 相依與驗收

Python 支援從 3.11 起，建議以 3.12 開發。執行 `uv sync --locked --extra dev --group dev`。目前使用 `mcp.server.fastmcp.FastMCP`，獨立程序鎖定 MCP 1.30.0。遷移 2.x 前先驗證工具結構、stdio、SSE、Streamable HTTP 和自訂路由。Starlette 1.10.0、Pydantic 2.14.4、pytest 9.2.0、mypy 2.4.1 及 Ruff 0.17.7 可與推導環境採同版。

用 `uv run --no-sync` 執行 `ruff check .`、`ruff format --check src tests scripts`、`mypy --no-incremental src tests`、`pytest tests` 及 `python scripts/check_project_consistency.py --check-tests`。新增測試時同步更新文件中的收集數。測試生成的資料可驗收封裝與欄位一致性，不能作為獨立臨床驗證。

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
