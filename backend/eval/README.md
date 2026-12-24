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

全部門檻達標時結束碼為 0，否則為 1。首次執行需下載重排序模型，之後可離線執行。

CI 只在檢索或評估相關檔案變動時執行評估（清單見 `.github/workflows/eval.yml` 的 `paths`）；也可在 GitHub 的 Actions 頁面選 `Eval` 按 `Run workflow`，或執行 `gh workflow run eval.yml` 手動觸發。

驗收門檻為 `Recall@3 >= 0.85`、引文有效率 `100%`、拒答 `3/3`；可答題作答率只報告。實測數字與限制見 [results.md](results.md)。
