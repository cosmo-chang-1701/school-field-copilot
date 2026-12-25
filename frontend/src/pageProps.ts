import type { Role } from "./api/types";

export type PageProps = {
  role: Role;
  onDirtyChange: (dirty: boolean) => void;
};
