# 檢索與引文評估

| 檔案 | 用途 |
| :-- | :-- |
| `dataset.json` | 驗收評估集：15 題（12 題可答、3 題不可答） |
| `calibration.json` | 校準集，只用來決定兩個分數門檻（含先前各版驗收題） |
| `hard.json` | 口語化的困難題，只呈現限制，不設門檻 |
| `run_eval.py` | 評估與門檻校準腳本 |
| `results.md` | 由 `run_eval.py` 產生的實測報告，請勿手動修改 |

在專案根目錄執行：

```bash
python backend/eval/run_eval.py               # 評估並更新 results.md
python backend/eval/run_eval.py --calibrate   # 只印出依校準集建議的門檻
```

全部門檻達標時結束碼為 0，未達標為 1。首次執行需下載重排序模型，之後可離線執行。

評估只在本機執行（`python backend/eval/run_eval.py`），改到檢索、門檻、題目或模型時請重跑並提交 `results.md`；CI 只跑不需模型的測試。

### 過期報告檢查

CI 不下載模型、不跑評估，改以 `backend/tests/test_eval_report.py` 比對已提交的 `results.md` 與目前的專案內容。

抓得到：

- `dataset.json`、`calibration.json`、`hard.json`、種子文件（`seed_data.DOCUMENTS` 的標題與內文、順序）有變更。
- 檢索門檻，或報告「其他設定」所列的 `config.py` 預設值有變更。
- 模型名稱、revision 的預設值，或 `requirements.lock` 中的 fastembed、onnxruntime 版本有變更。
- 報告的校準結果未註明「一致」，或逐題結果的題號與 `dataset.json` 不符。
- 報告中的 `Recall@3`、引文有效率、拒答數值未達驗收門檻。

抓不到：

- 程式邏輯改動（檢索、重排序、分塊、引文、問答、評估腳本），包含寫在程式裡的常數。
- 上列以外的套件版本、Python 版本或硬體造成的差異。
- 手動偽造的報告數值：測試只讀報告，不會重算分數。

因此通過這項檢查不代表結果仍可重現，改到相關程式時仍須在本機重跑評估。測試比對的是 `config.py` 的預設值，不受執行者的環境變數影響；以環境變數覆寫報告所列的門檻、設定或模型後產生的報告會使測試失敗。開啟 LLM（`LLM_BASE_URL` 與 `LLM_MODEL` 都有值）時 `run_eval.py` 不執行評估、不寫報告，結束碼為 2。

驗收門檻為 `Recall@3 >= 0.85`、引文有效率 `100%`、拒答 `3/3`；可答題作答率只報告。實測數字與限制見 [results.md](results.md)。
