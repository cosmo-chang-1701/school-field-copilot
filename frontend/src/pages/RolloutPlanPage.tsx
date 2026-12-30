import {
  EvalBenchmarkChart,
  RolloutTimelineChart,
} from "../components/charts/RolloutCharts";
import { PageHeader, StatusBadge } from "../components/ui";

const OBSERVATIONS = [
  {
    text: "教師查一項校內規定，假設要翻 3 份文件、花 10 分鐘。",
    measure: "第 1 週記錄 20 次查詢耗時",
  },
  {
    text: "行政人員假設每週重複回答同類問題 10 次。",
    measure: "第 1 週人工登記次數",
  },
  {
    text: "一份家長通知假設來回修改 2 次才核准。",
    measure: "第 1 週記錄 5 份文書的修改次數與耗時",
  },
];

const HYPOTHESES = [
  "附原文引文的答案，能讓查詢時間的中位數比基線減少 30%。",
  "找不到依據時明確拒答，比給出不確定的答案更能讓教師信任。試辦結束時以 9 人問卷確認，目標 7 人同意。",
  "範本草稿加上術語統一，能把家長通知的來回修改從 2 次降到 1 次。",
];

const SCOPE = [
  ["對象", "1 所學校、2 個處室、9 人（教師 6、行政 2、主管 1）。"],
  [
    "期間 6 週",
    "第 1 週不使用系統，記錄 20 次查詢耗時、5 份文書的耗時與修改次數、重複詢問次數作為基線；第 2 至 5 週試用；第 6 週檢討。",
  ],
  ["內容", "最多 10 份校內公開規範，3 種草稿。"],
  ["不包含", "學生個資、學習診斷、自動寄送訊息、校務系統串接。"],
  [
    "前提",
    "本 demo 的角色切換不是登入驗證，任何人都能切成主管。試辦期間家長通知一律仍以學校既有的書面核准為準；放入任何非公開資料前，須先補上身分驗證並通過校內資安審查。",
  ],
];

const SUCCESS_METRICS = [
  ["查詢時間中位數", "比基線減少 30% 以上", "第 1 週與第 5 週各 20 次查詢計時"],
  [
    "答案確實回答了問題",
    "30 筆中至少 24 筆",
    "行政人員人工抽查（引文出自原文不代表有回答到問題）",
  ],
  ["有答案的問題能作答", "20 題中至少 15 題", "以知識庫確有答案的題目測試"],
  ["該拒答就拒答", "10 題至少拒答 9 題", "以知識庫沒有答案的題目測試"],
  ["信任拒答", "9 人中至少 7 人同意", "第 6 週問卷"],
  ["家長通知來回修改次數", "中位數不超過 1 次", "人工登記"],
  [
    "每週使用人數",
    "9 人中至少 6 人",
    "每週人工簽記（系統只記角色，不識別個人）",
  ],
  ["未解問題結案", "80% 在 5 個工作日內", "每週檢視未解問題清單"],
  ["未經核准就外流的家長通知", "0 件", "主管核對發出的通知與書面核准紀錄"],
];

const DECISIONS = [
  {
    action: "立即停用",
    rule: "發生 1 件個資外洩，或 1 件未經核准的通知外流。",
    tone: "danger" as const,
  },
  {
    action: "暫停試用",
    rule: "30 筆抽查中，答案確實回答了問題的少於 18 筆；修正並重新抽查通過後才恢復。",
    tone: "warn" as const,
  },
  {
    action: "結束試辦",
    rule: "第 3 週結束時，每週使用人數少於 3 人。",
    tone: "warn" as const,
  },
  {
    action: "延長一次",
    rule: "未觸發停損，但有指標未達標；最多延長 2 週，只改善 1 個項目。延長後仍未達標則結束試辦。",
    tone: "neutral" as const,
  },
  {
    action: "擴大",
    rule: "全部指標達標；下一階段為 4 個處室、25 人、8 週。",
    tone: "good" as const,
  },
];

function Terms({ items }: { items: string[][] }) {
  return (
    <dl className="m-0 divide-y divide-grid">
      {items.map(([term, description]) => (
        <div
          key={term}
          className="grid grid-cols-1 gap-1 py-3 first:pt-0 last:pb-0 sm:grid-cols-[8rem_1fr] sm:gap-4"
        >
          <dt className="text-sm font-bold text-ink">{term}</dt>
          <dd className="m-0 text-sm leading-relaxed text-ink">{description}</dd>
        </div>
      ))}
    </dl>
  );
}

export function RolloutPlanPage() {
  return (
    <section>
      <PageHeader
        title="校園導入計畫（PoC）"
        description="虛構山海示範學校的 6 週最小試辦計畫與停損／擴大決策門檻。"
      />

      <p className="mb-6 rounded-r-[4px] border-l-4 border-pine bg-sheet px-4 py-3 text-sm font-semibold text-ink">
        本頁是以虛構的山海示範學校擬定的試辦計畫。除另有註明者外，所有數字都是假設或目標，尚未實測。
      </p>

      {/* 6 週試辦時程視覺化 */}
      <section className="panel mb-6 p-5 sm:p-6">
        <RolloutTimelineChart />
      </section>

      {/* 觀察與假設雙欄 */}
      <div className="mb-6 grid grid-cols-1 gap-5 lg:grid-cols-2">
        <section className="panel p-5 sm:p-6">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <h3 className="m-0 font-serif text-lg font-bold text-ink">
              校園行政觀察
            </h3>
            <StatusBadge tone="warn">情境假設，試辦第 1 週須量測</StatusBadge>
          </div>
          <ul className="m-0 flex flex-col gap-3 pl-5 text-sm leading-relaxed text-ink">
            {OBSERVATIONS.map((item) => (
              <li key={item.text}>
                <div>{item.text}</div>
                <span className="text-xs text-muted">
                  量測方式：{item.measure}
                </span>
              </li>
            ))}
          </ul>
        </section>

        <section className="panel p-5 sm:p-6">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <h3 className="m-0 font-serif text-lg font-bold text-ink">
              待驗證假設
            </h3>
            <StatusBadge tone="warn">假設，尚待驗證</StatusBadge>
          </div>
          <ul className="m-0 flex flex-col gap-3 pl-5 text-sm leading-relaxed text-ink">
            {HYPOTHESES.map((text) => (
              <li key={text}>{text}</li>
            ))}
          </ul>
        </section>
      </div>

      {/* 最小試辦範圍 */}
      <section className="panel mb-6 p-5 sm:p-6">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-2 border-b border-grid pb-3">
          <h3 className="m-0 font-serif text-lg font-bold text-ink">
            最小試辦範圍
          </h3>
          <StatusBadge tone="neutral">規劃目標</StatusBadge>
        </div>
        <Terms items={SCOPE} />
      </section>

      {/* 成功指標 + 合成自測差距圖 */}
      <section className="panel mb-6 p-5 sm:p-6">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
          <h3 className="m-0 font-serif text-lg font-bold text-ink">
            成功指標
          </h3>
          <StatusBadge tone="neutral">目標值</StatusBadge>
        </div>

        <div className="mb-5">
          <EvalBenchmarkChart />
        </div>

        <div
          className="table-wrap"
          tabIndex={0}
          role="region"
          aria-label="成功指標表格"
        >
          <table className="ledger-table">
            <thead>
              <tr>
                <th scope="col">指標</th>
                <th scope="col">目標</th>
                <th scope="col">量測方式</th>
              </tr>
            </thead>
            <tbody>
              {SUCCESS_METRICS.map(([metric, target, method]) => (
                <tr key={metric}>
                  <th scope="row">{metric}</th>
                  <td className="font-semibold tabular-nums text-pine">
                    {target}
                  </td>
                  <td className="text-muted">{method}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="mt-4 mb-0 text-xs leading-relaxed text-muted">
          自評省時有預設值，容易高估，只作參考，不用來決定是否擴大。本專案以合成資料自測時（以下為合成評估集的實測值，非試辦成果），可答題作答率約
          67%（口語化困難題約 30%），低於上述目標，試辦前須先改善。
        </p>
      </section>

      {/* 停損與擴大決策點 */}
      <section className="panel p-5 sm:p-6">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-2 border-b border-grid pb-3">
          <h3 className="m-0 font-serif text-lg font-bold text-ink">
            停損與擴大決策點
          </h3>
          <StatusBadge tone="neutral">目標門檻</StatusBadge>
        </div>
        <dl className="m-0 divide-y divide-grid">
          {DECISIONS.map((item) => (
            <div
              key={item.action}
              className="grid grid-cols-1 gap-2 py-3.5 first:pt-0 last:pb-0 sm:grid-cols-[8rem_1fr] sm:items-start sm:gap-4"
            >
              <dt>
                <StatusBadge tone={item.tone}>{item.action}</StatusBadge>
              </dt>
              <dd className="m-0 text-sm leading-relaxed text-ink">
                {item.rule}
              </dd>
            </div>
          ))}
        </dl>
      </section>
    </section>
  );
}
