"""預先下載重排序模型。

職責：讓映像建置或首次啟動前先備妥模型，之後可離線使用。
規格章節：第 5.2 節
實作里程碑：M4

用法：python -m app.download_model
"""

import sys

from app.services import reranker
from app.services.errors import UnavailableError


def main() -> int:
    """下載並載入模型；成功回傳 0，失敗回傳 1。"""
    try:
        reranker.preload()
    except UnavailableError as error:
        print(error.message, file=sys.stderr)
        return 1
    print("重排序模型已備妥。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
