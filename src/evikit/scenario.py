"""シナリオおよび手順のデータモデル。"""

from dataclasses import dataclass, field


@dataclass
class Step:
    """シナリオ内の 1 手順を表す。"""

    no: int
    mode: str = "auto"
    shots: list[str] = field(default_factory=list)
    note: str = ""
    do: str = ""


@dataclass
class Scenario:
    """実行対象のシナリオ全体を表す。"""

    case: int
    steps: list[Step] = field(default_factory=list)
    uses_edit_mode: bool = False
    cleanup: str = "go_home"
