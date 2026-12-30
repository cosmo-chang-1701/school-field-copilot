# SPEC: school-field-copilot (校園現場陪跑助理 Field Copilot)

> **給 AI 開發代理（Claude Code）的執行指引**：本索引與 `spec/` 下各章節合為單一事實來源（Single Source of Truth）。實作時須嚴格遵守所有架構約束、安全規範與驗收門檻；未列入實作範圍的功能一律不得自行擴充。

---

## 章節索引

章節編號（如 §5.2）沿用至各檔案。

| 章節 | 內容 |
|:---|:---|
| §1 | [專案定位與核心約束](spec/01-overview.md) |
| §2 | [技術棧與專案架構](spec/02-architecture.md) |
| §3 | [資料層規格（SQLite）](spec/03-data-model.md) |
| §4 | [權限控制（RBAC）](spec/04-rbac.md) |
| §5 | [核心演算法與業務邏輯](spec/05-algorithms.md) |
| §6 | [MCP Server 規格](spec/06-mcp-server.md) |
| §7 | [前端與視覺規格](spec/07-frontend.md) |
| §8 | [明確排除（Out of Scope）](spec/08-out-of-scope.md) |
| §9 | [Docker 與 CI 規格](spec/09-docker-ci.md) |
| §10 | [實作里程碑與驗收定義（DoD）](spec/10-milestones.md) |
| §11 | [HTTP API 契約](spec/11-api.md) |

---

## 相關文件（不是規格）

下列文件供操作與閱讀參考，不屬於上述單一事實來源；內容與規格不一致時以規格為準。

- [部署與設定](deployment.md)
- [本機開發](development.md)
- [已知限制](limitations.md)
