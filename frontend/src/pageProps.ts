import type { Role } from "./api/types";

export type PageProps = {
  role: Role;
  onDirtyChange: (dirty: boolean) => void;
  /** 僅保持掛載的提問頁會收到：目前是否顯示中。 */
  active?: boolean;
};
