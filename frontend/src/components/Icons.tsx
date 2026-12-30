import type { SVGProps } from "react";

type IconProps = SVGProps<SVGSVGElement>;

function IconBase({ children, className = "h-4 w-4 shrink-0", ...props }: IconProps) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.75}
      strokeLinecap="square"
      strokeLinejoin="miter"
      aria-hidden="true"
      className={className}
      {...props}
    >
      {children}
    </svg>
  );
}

/** 品牌標誌：公文夾與書籤索引（幾何線條，不使用機器人圖示） */
export function BrandMarkIcon(props: IconProps) {
  return (
    <IconBase {...props}>
      <path d="M5 4h14v16H5z" />
      <path d="M9 4v16" />
      <path d="M12.5 9h4M12.5 13h4" />
    </IconBase>
  );
}

export function OverviewIcon(props: IconProps) {
  return (
    <IconBase {...props}>
      <rect x="3" y="4" width="8" height="7" />
      <rect x="13" y="4" width="8" height="11" />
      <rect x="3" y="13" width="8" height="7" />
      <rect x="13" y="17" width="8" height="3" />
    </IconBase>
  );
}

export function AskIcon(props: IconProps) {
  return (
    <IconBase {...props}>
      <path d="M4 5h16v12H9l-5 4V5z" />
      <path d="M8 9h8M8 13h5" />
    </IconBase>
  );
}

export function DraftsIcon(props: IconProps) {
  return (
    <IconBase {...props}>
      <path d="M6 3h9l4 4v14H6z" />
      <path d="M14 3v5h5" />
      <path d="M9 12h7M9 16h5" />
    </IconBase>
  );
}

export function RolloutIcon(props: IconProps) {
  return (
    <IconBase {...props}>
      <path d="M4 19V5" />
      <path d="M4 19h16" />
      <path d="M7 9h6v3H7z" />
      <path d="M10 14h8v3h-8z" />
    </IconBase>
  );
}

export function KnowledgeIcon(props: IconProps) {
  return (
    <IconBase {...props}>
      <path d="M4 6h7l2 2h7v11H4z" />
      <path d="M4 11h16" />
    </IconBase>
  );
}

export function RefreshIcon(props: IconProps) {
  return (
    <IconBase {...props}>
      <path d="M20 11a8 8 0 1 0-2.3 5.7" />
      <path d="M20 5v6h-6" />
    </IconBase>
  );
}

export function DownloadIcon(props: IconProps) {
  return (
    <IconBase {...props}>
      <path d="M12 4v11" />
      <path d="M7 11l5 5 5-5" />
      <path d="M5 20h14" />
    </IconBase>
  );
}

export function CopyIcon(props: IconProps) {
  return (
    <IconBase {...props}>
      <rect x="9" y="9" width="11" height="11" />
      <path d="M5 15V4h11" />
    </IconBase>
  );
}

export function PlusIcon(props: IconProps) {
  return (
    <IconBase {...props}>
      <path d="M12 5v14M5 12h14" />
    </IconBase>
  );
}

export function InfoIcon(props: IconProps) {
  return (
    <IconBase {...props}>
      <circle cx="12" cy="12" r="9" />
      <path d="M12 11v5M12 8h.01" />
    </IconBase>
  );
}
